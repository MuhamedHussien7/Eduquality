# Phase 1 — Account Management and Permission Scopes

## Implemented

- `super_admin`-only delegation and revocation of `user.manage` for an individual `quality_officer` `UserRoles` assignment.
- Delegations are linked by `user_role_id`. Revocation retains the history row and timestamp.
- Deactivation of a delegated quality officer revokes active delegations. Changing that assignment's role also revokes active delegations while preserving the assignment and history.
- Delegated quality officers can manage only `student`, `faculty_member`, and `dept_head` accounts within their assigned faculty scope.
- `super_admin` retains system-wide account administration.
- Account creation uses invitations. New accounts remain inactive and unverified until the recipient sets a password through the single-use invitation URL.
- Invitation tokens are generated with a cryptographically secure random source; only SHA-256 hashes are stored.
- Invitations expire after the configured number of hours and can be resent or cancelled. Resending revokes the prior pending invitation; deactivating an account also revokes any pending invitation so an old link cannot reactivate the account.
- Account edits, status changes, role changes, invitation actions, and delegation actions are written to `audit_logs`.
- Hard-delete account endpoints are not provided. Role changes update the existing role assignment in place; student and faculty-member profile rows are retained so linked academic history is not cascaded away.
- Account and invitation state transitions lock the target account row; invitation acceptance and cancellation also serialize on the invitation row to reduce races between activation, deactivation, resend, and cancellation. Delegated manager mutations lock the manager account and all active delegation rows, then revalidate the current scope inside the mutation transaction; grant/revoke operations serialize against officer account and delegation changes. Super-admin account and delegation mutations acquire a transaction-scoped PostgreSQL advisory lock before row locks, which also serializes last-active-super-admin protection and avoids cross-account lock-order deadlocks.
- The system prevents deactivating or demoting the last active system-level `super_admin`.

## Allowed roles for delegated managers

- `student`
- `faculty_member`
- `dept_head`

Delegated managers cannot create or promote accounts to `dean`, `vice_dean`, `quality_officer`, or `super_admin`.

## Email configuration

The backend uses the Resend API. Configure these variables in the repository-root `.env` file:

- `RESEND_API_KEY`: an API key with Sending access only.
- `RESEND_FROM_EMAIL`: a sender address/domain verified in Resend.
- `FRONTEND_BASE_URL`: frontend origin used to construct invitation links (default `http://localhost:5173`).
- `INVITATION_TTL_HOURS`: invitation lifetime in hours (default 24).

Do not commit `.env` or place the API key in frontend code. Until the Resend key and verified sender are configured, invitation creation returns a clear configuration error and the account remains inactive; no email is falsely reported as sent.

## Main API routes

- `GET /api/v1/roles`
- `GET /api/v1/user-management/academic-options` — returns only the academic hierarchy available to the current manager.
- `GET /api/v1/users`
- `POST /api/v1/users` — create inactive account and send invitation
- `PATCH /api/v1/users/{user_id}` — update basic details
- `PATCH /api/v1/users/{user_id}/status` — activate/deactivate verified accounts
- `PATCH /api/v1/users/{user_id}/role` — change role and academic assignment
- `POST /api/v1/users/{user_id}/invitations/resend`
- `DELETE /api/v1/users/{user_id}/invitations/{invitation_id}`
- `POST /api/v1/users/invitations/accept` — public single-use acceptance
- `GET /api/v1/user-management/quality-officers` — super admin only
- `GET /api/v1/user-management/delegations` — super admin only
- `POST /api/v1/user-management/delegations` — super admin only
- `DELETE /api/v1/user-management/delegations/{delegation_id}` — super admin only

## Academic scope validation

The API validates the selected university/faculty/department/program hierarchy. For students, the program determines the department and faculty; for department heads, the department determines the faculty. The backend does not trust client-side filtering as an authorization boundary.

## Current project scope

Bachelor's programs only. Multimedia-related scope is excluded for now. This document describes Phase 1 implementation only; later AI, RAG, analytics, and other planned modules remain separate.