import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models import (
    AuditLogs, Departments, Faculties, Programs, Roles, Students, FacultyMembers,
    UserInvitations, UserManagementDelegations, UserRoles, Universities, Users,
)
from app.services.invitation_email import InvitationEmailError, send_invitation_email
from app.services.user_management import UserManagementAccessError, get_user_management_context


MANAGEABLE_ROLE_CODES = {"student", "faculty_member", "dept_head"}
ALL_SYSTEM_ROLE_CODES = MANAGEABLE_ROLE_CODES | {
    "dean", "vice_dean", "quality_officer", "super_admin"
}


class AccountManagementError(Exception):
    def __init__(self, code: str, status_code: int = 422):
        self.code = code
        self.status_code = status_code
        super().__init__(code)


def _audit(db: Session, actor_id: int, action: str, user_id: int,
           details: str | None = None, entity_type: str = "user") -> None:
    db.add(AuditLogs(
        user_id=actor_id, action=action, entity_type=entity_type,
        entity_id=user_id, details=(details or "")[:2000] or None,
    ))


def _lock_super_admin_mutations(db: Session) -> None:
    db.execute(select(func.pg_advisory_xact_lock(20261224, 1)))


def _role_and_scope(db: Session, *, role_code: str, university_id: int,
                    faculty_id: int | None, department_id: int | None,
                    program_id: int | None) -> tuple[Roles, dict]:
    role = db.scalars(select(Roles).where(
        Roles.code == role_code, Roles.university_id.is_(None)
    )).first()
    if role is None:
        raise AccountManagementError("unknown_role")
    if db.get(Universities, university_id) is None:
        raise AccountManagementError("invalid_university")
    if program_id is not None:
        program = db.get(Programs, program_id)
        if program is None:
            raise AccountManagementError("invalid_program")
        department_id = program.department_id
    if department_id is not None:
        department = db.get(Departments, department_id)
        if department is None:
            raise AccountManagementError("invalid_department")
        if faculty_id is not None and faculty_id != department.faculty_id:
            raise AccountManagementError("department_faculty_mismatch")
        faculty_id = department.faculty_id
    if faculty_id is not None:
        faculty = db.get(Faculties, faculty_id)
        if faculty is None or faculty.university_id != university_id:
            raise AccountManagementError("faculty_university_mismatch")
    required = {
        "student": "program", "dept_head": "department",
        "faculty_member": "faculty", "dean": "faculty",
        "vice_dean": "faculty", "quality_officer": "faculty",
    }.get(role_code)
    if required == "program" and program_id is None:
        raise AccountManagementError("program_required")
    if required == "department" and department_id is None:
        raise AccountManagementError("department_required")
    if required == "faculty" and faculty_id is None:
        raise AccountManagementError("faculty_required")
    if role_code == "super_admin":
        faculty_id = department_id = program_id = None
    return role, {
        "university_id": university_id, "faculty_id": faculty_id,
        "department_id": department_id, "program_id": program_id,
    }


def _assert_scope(context: dict, scope: dict) -> None:
    if context["is_super_admin"]:
        return
    allowed = context["faculty_ids_by_university"].get(scope["university_id"], [])
    if scope["faculty_id"] is None or scope["faculty_id"] not in allowed:
        raise AccountManagementError("academic_scope_forbidden", 403)


def _refresh_delegated_manager_context(db: Session, actor: Users, context: dict) -> None:
    if context["is_super_admin"]:
        _lock_and_assert_super_admin(db, actor)
        return
    current_actor = db.scalars(
        select(Users).where(Users.id == actor.id).with_for_update()
    ).first()
    if current_actor is None or not current_actor.is_active:
        raise AccountManagementError("user_management_access_denied", 403)
    active_delegations = db.execute(
        select(UserManagementDelegations.id)
        .join(UserRoles, UserRoles.id == UserManagementDelegations.user_role_id)
        .join(Roles, Roles.id == UserRoles.role_id)
        .join(Faculties, Faculties.id == UserRoles.faculty_id)
        .join(Users, Users.id == UserRoles.user_id)
        .where(
            UserRoles.user_id == actor.id,
            Roles.code == "quality_officer",
            Roles.scope_level == "faculty",
            Roles.university_id.is_(None),
            UserRoles.university_id.is_not(None),
            UserRoles.faculty_id.is_not(None),
            Faculties.university_id == UserRoles.university_id,
            Users.is_active.is_(True),
            UserManagementDelegations.is_active.is_(True),
            UserManagementDelegations.revoked_at.is_(None),
        )
        .with_for_update(of=UserManagementDelegations)
    ).all()
    if not active_delegations:
        raise AccountManagementError("user_management_access_denied", 403)
    try:
        context.update(get_user_management_context(db, actor.id))
    except UserManagementAccessError as exc:
        raise AccountManagementError("user_management_access_denied", 403) from exc


def _target(db: Session, user_id: int, actor: Users, context: dict) -> Users:
    if user_id == actor.id:
        raise AccountManagementError("cannot_manage_self", 403)
    _refresh_delegated_manager_context(db, actor, context)
    user = db.scalars(
        select(Users).where(Users.id == user_id).with_for_update()
    ).first()
    if user is None:
        raise AccountManagementError("user_not_found", 404)
    assignments = db.execute(
        select(Roles.code, UserRoles.university_id, UserRoles.faculty_id)
        .join(UserRoles, UserRoles.role_id == Roles.id)
        .where(UserRoles.user_id == user_id)
    ).all()
    if not context["is_super_admin"]:
        if not assignments or any(row.code not in MANAGEABLE_ROLE_CODES for row in assignments):
            raise AccountManagementError("target_role_not_manageable", 403)
        for row in assignments:
            _assert_scope(context, {
                "university_id": row.university_id, "faculty_id": row.faculty_id
            })
    return user


def _new_invitation(db: Session, user: Users, actor_id: int):
    raw = secrets.token_urlsafe(48)
    invitation = UserInvitations(
        user_id=user.id, created_by=actor_id,
        token_hash=hashlib.sha256(raw.encode()).hexdigest(),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=get_settings().invitation_ttl_hours),
    )
    db.add(invitation)
    db.flush()
    return invitation, raw


def _send(invitation: UserInvitations, user: Users, raw: str) -> str | None:
    settings = get_settings()
    url = f"{settings.frontend_base_url.rstrip('/')}/accept-invitation?token={raw}"
    if settings.app_env.strip().lower() == "development":
        return url
    send_invitation_email(
        invitation_id=invitation.id, email=user.email,
        first_name=user.first_name, invitation_url=url,
    )
    return None


def create_invited_user(db: Session, *, actor: Users, context: dict, email: str,
                        first_name: str, last_name: str, phone: str | None,
                        role_code: str, university_id: int, faculty_id: int | None,
                        department_id: int | None, program_id: int | None,
                        student_code: str | None = None,
                        employee_code: str | None = None) -> Users:
    _refresh_delegated_manager_context(db, actor, context)
    allowed = ALL_SYSTEM_ROLE_CODES if context["is_super_admin"] else MANAGEABLE_ROLE_CODES
    if role_code not in allowed:
        raise AccountManagementError("role_not_assignable", 403)
    email = email.strip().lower()
    if not first_name.strip() or not last_name.strip():
        raise AccountManagementError("invalid_user_name")
    if db.scalars(select(Users.id).where(func.lower(Users.email) == email)).first():
        raise AccountManagementError("email_already_registered", 409)
    role, scope = _role_and_scope(
        db, role_code=role_code, university_id=university_id, faculty_id=faculty_id,
        department_id=department_id, program_id=program_id,
    )
    _assert_scope(context, scope)
    student_code = student_code.strip() if isinstance(student_code, str) else None
    employee_code = employee_code.strip() if isinstance(employee_code, str) else None
    if isinstance(phone, str):
        phone = phone.strip() or None
    if role_code == "student" and not student_code:
        raise AccountManagementError("student_code_required")
    if role_code == "faculty_member" and not employee_code:
        raise AccountManagementError("employee_code_required")
    user = Users(
        email=email, password_hash=hash_password(secrets.token_urlsafe(48)),
        first_name=first_name.strip(), last_name=last_name.strip(), phone=phone,
        is_active=False, is_verified=False,
    )
    try:
        db.add(user)
        db.flush()
        db.add(UserRoles(user_id=user.id, role_id=role.id, assigned_by=actor.id, **scope))
        if role_code == "student":
            db.add(Students(
                user_id=user.id, university_id=university_id,
                student_code=student_code.strip(), program_id=program_id,
            ))
        if role_code == "faculty_member":
            db.add(FacultyMembers(
                user_id=user.id, university_id=university_id,
                employee_code=employee_code.strip(), department_id=department_id,
            ))
        invitation, raw = _new_invitation(db, user, actor.id)
        _audit(db, actor.id, "user.invitation.create", user.id, f"role={role_code}")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AccountManagementError("account_creation_conflict", 409) from exc
    try:
        invitation_url = _send(invitation, user, raw)
    except InvitationEmailError as exc:
        invitation.revoked_at = datetime.now(timezone.utc)
        db.commit()
        raise AccountManagementError(str(exc), 503) from exc
    return user, invitation_url


def list_managed_users(db: Session, context: dict) -> list[Users]:
    stmt = select(Users).join(UserRoles, UserRoles.user_id == Users.id).join(
        Roles, Roles.id == UserRoles.role_id
    )
    if not context["is_super_admin"]:
        scopes = [
            (UserRoles.university_id == university_id) & UserRoles.faculty_id.in_(faculty_ids)
            for university_id, faculty_ids in context["faculty_ids_by_university"].items()
        ]
        in_scope_assignment = or_(*scopes)
        disallowed_assignment = select(UserRoles.id).join(
            Roles, Roles.id == UserRoles.role_id
        ).where(
            UserRoles.user_id == Users.id,
            or_(
                Roles.code.notin_(MANAGEABLE_ROLE_CODES),
                ~in_scope_assignment,
            ),
        ).exists()
        stmt = stmt.where(
            Roles.code.in_(MANAGEABLE_ROLE_CODES),
            in_scope_assignment,
            ~disallowed_assignment,
        )
    return db.scalars(stmt.distinct().order_by(Users.id.desc())).all()


def update_basic_details(db: Session, *, actor: Users, context: dict,
                         user_id: int, changes: dict) -> Users:
    user = _target(db, user_id, actor, context)
    allowed = {"first_name", "last_name", "phone"}
    if not changes or set(changes) - allowed:
        raise AccountManagementError("invalid_user_update")
    for key, value in changes.items():
        if key in {"first_name", "last_name"}:
            if not isinstance(value, str) or not value.strip():
                raise AccountManagementError("invalid_user_name")
            value = value.strip()
        elif key == "phone" and isinstance(value, str):
            value = value.strip() or None
        setattr(user, key, value)
    _audit(db, actor.id, "user.update", user.id, ",".join(sorted(changes)))
    db.commit()
    return user


def set_user_active(db: Session, *, actor: Users, context: dict,
                    user_id: int, is_active: bool) -> Users:
    user = _target(db, user_id, actor, context)
    if is_active and not user.is_verified:
        raise AccountManagementError("pending_invitation_requires_acceptance", 409)
    if not is_active:
        is_admin = db.execute(
            select(UserRoles.id).join(Roles, Roles.id == UserRoles.role_id)
            .where(
                UserRoles.user_id == user.id,
                Roles.code == "super_admin",
                Roles.university_id.is_(None),
            ).limit(1)
        ).first()
        if is_admin and user.is_active:
            _lock_super_admin_mutations(db)
            active_admins = db.execute(
                select(func.count(func.distinct(Users.id)))
                .join(UserRoles, UserRoles.user_id == Users.id)
                .join(Roles, Roles.id == UserRoles.role_id)
                .where(
                    Users.is_active.is_(True),
                    Roles.code == "super_admin",
                    Roles.university_id.is_(None),
                )
            ).scalar_one()
            if active_admins <= 1:
                raise AccountManagementError("cannot_disable_last_super_admin", 409)
        now = datetime.now(timezone.utc)
        pending_invitations = db.scalars(select(UserInvitations).where(
            UserInvitations.user_id == user.id,
            UserInvitations.accepted_at.is_(None),
            UserInvitations.revoked_at.is_(None),
        )).all()
        for invitation in pending_invitations:
            invitation.revoked_at = now
            _audit(
                db, actor.id, "user.invitation.auto_revoke",
                user.id, f"invitation_id={invitation.id};reason=user_deactivated",
            )
        active_delegations = db.scalars(
            select(UserManagementDelegations)
            .join(UserRoles, UserRoles.id == UserManagementDelegations.user_role_id)
            .where(
                UserRoles.user_id == user.id,
                UserManagementDelegations.is_active.is_(True),
            )
        ).all()
        for delegation in active_delegations:
            delegation.is_active = False
            delegation.revoked_at = now
            _audit(
                db, actor.id, "user_management.delegation.auto_revoke",
                user.id, f"delegation_id={delegation.id};reason=user_deactivated",
            )
    user.is_active = is_active
    _audit(db, actor.id, "user.activate" if is_active else "user.deactivate", user.id)
    db.commit()
    return user


def change_user_role(db: Session, *, actor: Users, context: dict, user_id: int,
                     role_code: str, university_id: int, faculty_id: int | None,
                     department_id: int | None, program_id: int | None,
                     student_code: str | None = None, employee_code: str | None = None) -> Users:
    user = _target(db, user_id, actor, context)
    allowed = ALL_SYSTEM_ROLE_CODES if context["is_super_admin"] else MANAGEABLE_ROLE_CODES
    if role_code not in allowed:
        raise AccountManagementError("role_not_assignable", 403)
    if role_code != "super_admin" and user.is_active:
        target_is_super_admin = db.execute(
            select(UserRoles.id).join(Roles, Roles.id == UserRoles.role_id)
            .where(
                UserRoles.user_id == user.id,
                Roles.code == "super_admin",
                Roles.university_id.is_(None),
            )
            .limit(1)
        ).first()
        if target_is_super_admin:
            _lock_super_admin_mutations(db)
            active_admins = db.execute(
                select(func.count(func.distinct(Users.id)))
                .join(UserRoles, UserRoles.user_id == Users.id)
                .join(Roles, Roles.id == UserRoles.role_id)
                .where(
                    Users.is_active.is_(True),
                    Roles.code == "super_admin",
                    Roles.university_id.is_(None),
                )
            ).scalar_one()
            if active_admins <= 1:
                raise AccountManagementError("cannot_remove_last_super_admin", 409)
    role, scope = _role_and_scope(
        db, role_code=role_code, university_id=university_id, faculty_id=faculty_id,
        department_id=department_id, program_id=program_id,
    )
    _assert_scope(context, scope)
    assignment_rows = db.scalars(
        select(UserRoles).where(UserRoles.user_id == user.id).order_by(UserRoles.id)
    ).all()
    if len(assignment_rows) > 1:
        raise AccountManagementError("multiple_role_assignments_require_review", 409)
    student_code = student_code.strip() if isinstance(student_code, str) else None
    employee_code = employee_code.strip() if isinstance(employee_code, str) else None
    if role_code == "student" and not student_code and db.scalars(
        select(Students).where(Students.user_id == user.id)
    ).first() is None:
        raise AccountManagementError("student_code_required")
    if role_code == "faculty_member" and not employee_code and db.scalars(
        select(FacultyMembers).where(FacultyMembers.user_id == user.id)
    ).first() is None:
        raise AccountManagementError("employee_code_required")

    assignment = assignment_rows[0] if assignment_rows else None
    if assignment is not None:
        now = datetime.now(timezone.utc)
        active_delegations = db.scalars(select(UserManagementDelegations).where(
            UserManagementDelegations.user_role_id == assignment.id,
            UserManagementDelegations.is_active.is_(True),
        )).all()
        for delegation in active_delegations:
            delegation.is_active = False
            delegation.revoked_at = now
            _audit(
                db, actor.id, "user_management.delegation.auto_revoke",
                user.id, f"delegation_id={delegation.id};reason=role_changed",
            )
        assignment.role_id = role.id
        assignment.university_id = scope["university_id"]
        assignment.faculty_id = scope["faculty_id"]
        assignment.department_id = scope["department_id"]
        assignment.program_id = scope["program_id"]
        assignment.assigned_by = actor.id
    else:
        assignment = UserRoles(user_id=user.id, role_id=role.id, assigned_by=actor.id, **scope)
        db.add(assignment)

    if role_code == "student":
        profile = db.scalars(select(Students).where(Students.user_id == user.id)).first()
        if profile is None:
            db.add(Students(
                user_id=user.id, university_id=university_id,
                student_code=student_code.strip(), program_id=program_id,
            ))
        else:
            profile.university_id = university_id
            profile.program_id = program_id
            if student_code:
                profile.student_code = student_code.strip()
    if role_code == "faculty_member":
        profile = db.scalars(select(FacultyMembers).where(FacultyMembers.user_id == user.id)).first()
        if profile is None:
            db.add(FacultyMembers(
                user_id=user.id, university_id=university_id,
                employee_code=employee_code.strip(), department_id=department_id,
            ))
        else:
            profile.university_id = university_id
            profile.department_id = department_id
            if employee_code:
                profile.employee_code = employee_code.strip()
    _audit(db, actor.id, "user.role_change", user.id, f"role={role_code}")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AccountManagementError("role_assignment_conflict", 409) from exc
    return user

def resend_user_invitation(db: Session, *, actor: Users, context: dict, user_id: int) -> str | None:
    user = _target(db, user_id, actor, context)
    if user.is_active or user.is_verified:
        raise AccountManagementError("user_already_active_or_verified", 409)
    now = datetime.now(timezone.utc)
    db.query(UserInvitations).filter(
        UserInvitations.user_id == user.id,
        UserInvitations.accepted_at.is_(None), UserInvitations.revoked_at.is_(None),
    ).update({"revoked_at": now}, synchronize_session=False)
    invitation, raw = _new_invitation(db, user, actor.id)
    _audit(db, actor.id, "user.invitation.resend", user.id)
    db.commit()
    try:
        return _send(invitation, user, raw)
    except InvitationEmailError as exc:
        invitation.revoked_at = datetime.now(timezone.utc)
        db.commit()
        raise AccountManagementError(str(exc), 503) from exc


def cancel_user_invitation(db: Session, *, actor: Users, context: dict,
                           user_id: int, invitation_id: int) -> None:
    user = _target(db, user_id, actor, context)
    invitation = db.scalars(select(UserInvitations).where(
        UserInvitations.id == invitation_id, UserInvitations.user_id == user.id,
        UserInvitations.accepted_at.is_(None), UserInvitations.revoked_at.is_(None),
    ).with_for_update()).first()
    if invitation is None:
        raise AccountManagementError("pending_invitation_not_found", 404)
    invitation.revoked_at = datetime.now(timezone.utc)
    _audit(db, actor.id, "user.invitation.cancel", user.id, f"invitation_id={invitation.id}")
    db.commit()


def accept_user_invitation(db: Session, *, token: str, password: str) -> None:
    if len(password.encode("utf-8")) > 72:
        raise AccountManagementError("password_too_long_bytes")
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    candidate_user_id = db.scalar(select(UserInvitations.user_id).where(
        UserInvitations.token_hash == token_hash
    ))
    if candidate_user_id is None:
        raise AccountManagementError("invalid_or_expired_invitation", 400)
    user = db.scalars(
        select(Users).where(Users.id == candidate_user_id).with_for_update()
    ).first()
    if user is None or user.is_active:
        raise AccountManagementError("invalid_or_expired_invitation", 400)
    invitation = db.scalars(select(UserInvitations).where(
        UserInvitations.token_hash == token_hash,
        UserInvitations.user_id == user.id,
        UserInvitations.accepted_at.is_(None), UserInvitations.revoked_at.is_(None),
        UserInvitations.expires_at > datetime.now(timezone.utc),
    ).with_for_update()).first()
    if invitation is None:
        raise AccountManagementError("invalid_or_expired_invitation", 400)
    user.password_hash = hash_password(password)
    user.is_active = True
    user.is_verified = True
    invitation.accepted_at = datetime.now(timezone.utc)
    _audit(db, user.id, "user.invitation.accept", user.id)
    db.commit()


def list_quality_officer_assignments(db: Session) -> list[dict]:
    rows = db.execute(select(
        UserRoles.id, Users.id.label("user_id"), Users.email,
        Users.first_name, Users.last_name, UserRoles.university_id, UserRoles.faculty_id,
    ).join(Users, Users.id == UserRoles.user_id)
      .join(Roles, Roles.id == UserRoles.role_id)
      .join(Faculties, Faculties.id == UserRoles.faculty_id)
      .where(
          Users.is_active.is_(True), Roles.code == "quality_officer",
          Roles.scope_level == "faculty", Roles.university_id.is_(None),
          UserRoles.university_id.is_not(None), UserRoles.faculty_id.is_not(None),
          Faculties.university_id == UserRoles.university_id,
      ).order_by(Users.email)).all()
    return [{
        "user_role_id": r.id, "user_id": r.user_id, "email": r.email,
        "name": f"{r.first_name} {r.last_name}",
        "university_id": r.university_id, "faculty_id": r.faculty_id,
    } for r in rows]


def _lock_and_assert_super_admin(db: Session, actor: Users) -> None:
    _lock_super_admin_mutations(db)
    current_actor = db.scalars(
        select(Users).where(Users.id == actor.id).with_for_update()
    ).first()
    if current_actor is None or not current_actor.is_active:
        raise AccountManagementError("super_admin_required", 403)
    is_admin = db.execute(
        select(UserRoles.id)
        .join(Roles, Roles.id == UserRoles.role_id)
        .where(
            UserRoles.user_id == current_actor.id,
            Roles.code == "super_admin",
            Roles.university_id.is_(None),
        )
        .limit(1)
    ).first()
    if is_admin is None:
        raise AccountManagementError("super_admin_required", 403)


def grant_user_management_delegation(db: Session, *, actor: Users, user_role_id: int):
    _lock_and_assert_super_admin(db, actor)
    assignment = db.execute(select(Users.id)
        .join(UserRoles, UserRoles.user_id == Users.id)
        .join(Roles, Roles.id == UserRoles.role_id)
        .join(Faculties, Faculties.id == UserRoles.faculty_id)
        .where(
            UserRoles.id == user_role_id, UserRoles.user_id != actor.id,
            Users.is_active.is_(True), Roles.code == "quality_officer",
            Roles.scope_level == "faculty", Roles.university_id.is_(None),
            UserRoles.university_id.is_not(None), UserRoles.faculty_id.is_not(None),
            Faculties.university_id == UserRoles.university_id,
        )
        .with_for_update(of=Users)).first()
    if assignment is None:
        raise AccountManagementError("invalid_quality_officer_assignment")
    active = db.scalars(select(UserManagementDelegations).where(
        UserManagementDelegations.user_role_id == user_role_id,
        UserManagementDelegations.is_active.is_(True),
    )).first()
    if active:
        raise AccountManagementError("delegation_already_active", 409)
    delegation = UserManagementDelegations(
        user_role_id=user_role_id, granted_by=actor.id, is_active=True,
    )
    db.add(delegation)
    try:
        db.flush()
        _audit(
            db, actor.id, "user_management.delegation.grant", delegation.id,
            f"user_role_id={user_role_id}", entity_type="user_management_delegation",
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AccountManagementError("delegation_already_active", 409) from exc
    return delegation


def revoke_user_management_delegation(db: Session, *, actor: Users, delegation_id: int) -> None:
    _lock_and_assert_super_admin(db, actor)
    delegation = db.scalars(
        select(UserManagementDelegations)
        .where(UserManagementDelegations.id == delegation_id)
        .with_for_update()
    ).first()
    if delegation is None or not delegation.is_active:
        raise AccountManagementError("active_delegation_not_found", 404)
    delegation.is_active = False
    delegation.revoked_at = datetime.now(timezone.utc)
    _audit(
        db, actor.id, "user_management.delegation.revoke", delegation.id,
        f"user_role_id={delegation.user_role_id}",
        entity_type="user_management_delegation",
    )
    db.commit()


def list_user_management_delegations(db: Session) -> list[dict]:
    rows = db.execute(select(
        UserManagementDelegations.id, UserManagementDelegations.user_role_id,
        UserManagementDelegations.granted_by, UserManagementDelegations.is_active,
        UserManagementDelegations.created_at, UserManagementDelegations.revoked_at,
        Users.id.label("user_id"), Users.email, Users.first_name, Users.last_name,
        UserRoles.university_id, UserRoles.faculty_id,
    ).join(UserRoles, UserRoles.id == UserManagementDelegations.user_role_id)
      .join(Users, Users.id == UserRoles.user_id)
      .order_by(UserManagementDelegations.created_at.desc())).all()
    return [{
        "id": r.id, "user_role_id": r.user_role_id, "granted_by": r.granted_by,
        "is_active": r.is_active, "created_at": r.created_at, "revoked_at": r.revoked_at,
        "user_id": r.user_id, "email": r.email, "name": f"{r.first_name} {r.last_name}",
        "university_id": r.university_id, "faculty_id": r.faculty_id,
    } for r in rows]
