const MESSAGES = {
  duplicate: "هذا الكود مستخدم بالفعل. اختاري كودًا مختلفًا.",
  has_children: "لا يمكن الحذف لأن به عناصر تابعة. احذفي العناصر التابعة أولًا.",
  invalid_reference: "العنصر الأب غير موجود. حدّثي الصفحة وحاولي مرة أخرى.",
  invalid_value: "القيم المدخلة غير صحيحة، تأكدي من التواريخ.",
  forbidden: "ليس لديك صلاحية لتنفيذ هذا الإجراء.",
  not_found: "العنصر غير موجود، ربما تم حذفه. حدّثي الصفحة.",
};

export function errorMessage(err) {
  if (err?.status === 422 && Array.isArray(err.detail)) {
    return "القيم المدخلة غير صحيحة. تأكدي من الحقول والتواريخ.";
  }
  if (err?.detail in MESSAGES) return MESSAGES[err.detail];
  if (err?.status === undefined) return "تعذر الاتصال بالخادم.";
  return "حدث خطأ غير متوقع. حاولي مرة أخرى.";
}
