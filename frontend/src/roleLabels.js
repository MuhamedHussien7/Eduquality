export const ROLE_LABELS = {
  super_admin: "مدير النظام",
  dean: "عميد الكلية",
  vice_dean: "وكيل الكلية",
  dept_head: "رئيس القسم",
  quality_officer: "مسؤول الجودة",
  faculty_member: "عضو هيئة تدريس",
  student: "طالب",
};

export const roleLabel = (role) => ROLE_LABELS[role.code] ?? role.name;
