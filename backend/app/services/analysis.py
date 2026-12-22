"""Survey results: per-question statistics, section averages, comment analysis, and saved analysis runs."""
import datetime as dt
import math
from collections import Counter

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import (AcademicYears, Courses, CourseSections, Departments, Enrollments, Feedback, ModelVersions,
                        Programs, ScheduleEntries, ScheduleUploads, SemesterSurveyCycles, Semesters,
                        SentimentResults, SurveyAnalysisRuns, SurveyAnswers, SurveyGenerationBatches,
                        SurveyQuestions, SurveyQuestionSnapshotOptions, SurveyQuestionStats, SurveyResponses,
                        SurveyTemplates, TopicResults)
from app.services import nlp_ar

DEFAULT_THRESHOLDS = {"low_below": 70, "excellent_from": 80}
BAND_LABELS = {"low": "عدم رضا", "satisfied": "راضي", "excellent": "تحقق بشكل منتظم وبجودة عالية"}
MAX_COMMENTS_SHOWN = 200
MODEL_NAME, MODEL_VERSION = "arabic-rule-based", "1.0"


def band(satisfaction: float, th: dict) -> str:
    if satisfaction < th["low_below"]:
        return "low"
    return "satisfied" if satisfaction < th["excellent_from"] else "excellent"


def pct(count: int, total: int) -> int:
    return int(100 * count / total + 0.5) if total else 0


def _info(db: Session, survey) -> dict:
    section = db.get(CourseSections, survey.course_section_id) if survey.course_section_id else None
    course = db.get(Courses, section.course_id) if section else None
    dept = db.get(Departments, course.department_id) if course and course.department_id else None
    program = db.get(Programs, survey.program_id) if survey.program_id else None
    sem = db.get(Semesters, survey.semester_id) if survey.semester_id else None
    year = db.get(AcademicYears, sem.academic_year_id) if sem else None
    level, instructors = None, []
    if survey.generation_batch_id:
        batch = db.get(SurveyGenerationBatches, survey.generation_batch_id)
        upload = db.get(ScheduleUploads, batch.schedule_upload_id) if batch and batch.schedule_upload_id else None
        if upload:
            level = upload.level
            names = db.scalars(select(ScheduleEntries.raw_instructor).where(
                ScheduleEntries.schedule_upload_id == upload.id,
                ScheduleEntries.course_section_id == survey.course_section_id,
                ScheduleEntries.raw_instructor.is_not(None)).order_by(ScheduleEntries.id)).all()
            instructors = list(dict.fromkeys(names))
    return {"course_name": course.name if course else survey.title, "course_code": course.course_code if course else "",
            "department": dept.name if dept else None, "program": program.name if program else None,
            "level": level, "semester": sem.name if sem else "", "year": year.name if year else "",
            "section_code": section.section_code if section else None, "instructors": instructors}


def compute_results(db: Session, survey) -> dict:
    tpl = db.get(SurveyTemplates, survey.template_id) if survey.template_id else None
    th = {**DEFAULT_THRESHOLDS, **((tpl.satisfaction_thresholds if tpl else None) or {})}

    questions = db.scalars(select(SurveyQuestions).where(SurveyQuestions.survey_id == survey.id)
                           .order_by(SurveyQuestions.display_order, SurveyQuestions.id)).all()
    options = {}
    for o in db.scalars(select(SurveyQuestionSnapshotOptions).where(
            SurveyQuestionSnapshotOptions.question_id.in_([q.id for q in questions]))
            .order_by(SurveyQuestionSnapshotOptions.display_order)):
        options.setdefault(o.question_id, []).append(o)

    responses = db.scalar(select(func.count()).select_from(SurveyResponses).where(SurveyResponses.survey_id == survey.id))
    enrolled = db.scalar(select(func.count()).select_from(Enrollments).where(
        Enrollments.course_section_id == survey.course_section_id,
        Enrollments.enrollment_status.notin_(["dropped", "withdrawn"]))) if survey.course_section_id else 0

    counts = {}   # (question_id, option_id) -> n
    for qid, oid, n in db.execute(select(SurveyAnswers.question_id, SurveyAnswers.selected_option_id, func.count())
                                  .join(SurveyResponses, SurveyResponses.id == SurveyAnswers.response_id)
                                  .where(SurveyResponses.survey_id == survey.id,
                                         SurveyAnswers.selected_option_id.is_not(None))
                                  .group_by(SurveyAnswers.question_id, SurveyAnswers.selected_option_id)):
        counts[(qid, oid)] = n

    sections, number = [], 0
    for q in questions:
        if q.question_type != "likert":
            continue
        number += 1
        opts = options.get(q.id, [])
        per_option = [counts.get((q.id, o.id), 0) for o in opts]
        n = sum(per_option)
        values = [float(o.option_value or 0) for o in opts]
        mean = sum(c * v for c, v in zip(per_option, values)) / n if n else None
        top = max(values) if values else 5
        satisfaction = round(100 * mean / top, 1) if mean is not None else None
        var = sum(c * (v - mean) ** 2 for c, v in zip(per_option, values)) / (n - 1) if n > 1 else 0.0
        item = {
            "id": q.id, "no": number, "text": q.question_text, "answered": n,
            "options": [{"text": o.option_text, "value": float(o.option_value or 0), "count": c, "pct": pct(c, n)}
                        for o, c in zip(opts, per_option)],
            "mean": round(mean, 3) if mean is not None else None, "std_dev": round(math.sqrt(var), 3),
            "satisfaction": satisfaction, "band": band(satisfaction, th) if satisfaction is not None else None,
            "positive_pct": pct(sum(c for c, v in zip(per_option, values) if v >= 4), n),
            "neutral_pct": pct(sum(c for c, v in zip(per_option, values) if v == 3), n),
            "negative_pct": pct(sum(c for c, v in zip(per_option, values) if v <= 2), n),
        }
        title = q.section_title or ""
        if not sections or sections[-1]["title"] != title:
            sections.append({"title": title, "questions": []})
        sections[-1]["questions"].append(item)

    scored = [x["satisfaction"] for s in sections for x in s["questions"] if x["satisfaction"] is not None]
    for s in sections:
        vals = [x["satisfaction"] for x in s["questions"] if x["satisfaction"] is not None]
        s["average"] = round(sum(vals) / len(vals), 1) if vals else None
        s["band"] = band(s["average"], th) if vals else None
    overall = round(sum(scored) / len(scored), 1) if scored else None

    # ---- open questions
    feedback_by_answer = dict(db.execute(select(Feedback.survey_answer_id, Feedback.id).where(
        Feedback.survey_id == survey.id, Feedback.survey_answer_id.is_not(None))).all())
    open_questions = []
    for q in questions:
        if q.question_type != "text":
            continue
        kind = nlp_ar.question_kind(q.question_text)
        comments, answered = [], set()
        for aid, text in db.execute(select(SurveyAnswers.id, SurveyAnswers.answer_text).where(
                SurveyAnswers.question_id == q.id, SurveyAnswers.answer_text.is_not(None)).order_by(SurveyAnswers.id)):
            items = nlp_ar.split_items(text)
            if not items:
                continue
            answered.add(aid)
            for item in items:          # one answer box can hold several comments
                label, conf = nlp_ar.sentiment(item, kind)
                comments.append({"answer_id": aid, "feedback_id": feedback_by_answer.get(aid), "text": item,
                                 "sentiment": label, "confidence": conf, "is_none": nlp_ar.is_none_comment(item),
                                 "topics": [{"label": t, "confidence": c} for t, c in nlp_ar.topics(item)]})
        real = [c for c in comments if not c["is_none"]]
        open_questions.append({"id": q.id, "text": q.question_text, "kind": kind, "count": len(answered),
                               "none_count": len(comments) - len(real), "items": len(comments), "themes": nlp_ar.summarize_themes(comments),
                               "comments": real[:MAX_COMMENTS_SHOWN], "more": max(0, len(real) - MAX_COMMENTS_SHOWN),
                               "all_comments": comments})

    result = {
        "survey_id": survey.id, "title": survey.title, **_info(db, survey), "thresholds": th,
        "enrolled": enrolled, "responses": responses,
        "response_rate": round(100 * responses / enrolled, 1) if enrolled else None,
        "sections": sections, "overall": overall, "overall_band": band(overall, th) if overall is not None else None,
        "open_questions": open_questions,
    }
    result["executive_summary"] = executive_summary(result)
    return result


def executive_summary(r: dict) -> str:
    if not r["responses"]:
        return "لا توجد استجابات على هذا الاستبيان حتى الآن."
    parts = [f"بلغ عدد الاستجابات {r['responses']}"
             + (f" من {r['enrolled']} طالب ({r['response_rate']}%)." if r["enrolled"] else ".")]
    if r["response_rate"] is not None and r["response_rate"] < 30:
        parts.append("نسبة الاستجابة منخفضة، ويُفضّل تفسير النتائج بحذر.")
    if r["overall"] is not None:
        parts.append(f"المتوسط العام لرضا الطلاب عن المقرر {r['overall']}% ({BAND_LABELS[r['overall_band']]}).")
    items = [x for s in r["sections"] for x in s["questions"] if x["satisfaction"] is not None]
    if items:
        hi, lo = max(items, key=lambda x: x["satisfaction"]), min(items, key=lambda x: x["satisfaction"])
        parts.append(f"أعلى بند: ({hi['no']}) {hi['text']} بنسبة {hi['satisfaction']}%.")
        if lo["id"] != hi["id"]:
            parts.append(f"أقل بند: ({lo['no']}) {lo['text']} بنسبة {lo['satisfaction']}%.")
    weak = [x for x in items if x["band"] == "low"]
    if weak:
        parts.append(f"عدد البنود التي جاءت أقل من {r['thresholds']['low_below']}%: {len(weak)}.")
    for q in r["open_questions"]:
        if q["themes"] and q["kind"] in ("disliked", "suggestion"):
            top = "، ".join(f"{t['label']} ({t['count']})" for t in q["themes"][:3])
            parts.append(("أبرز ما لم يعجب الطلاب: " if q["kind"] == "disliked" else "أبرز اقتراحات الطلاب: ") + top + ".")
    return " ".join(parts)


# ------------------------------------------------------------------ saving a run
def _model_version(db: Session) -> ModelVersions:
    mv = db.scalars(select(ModelVersions).where(ModelVersions.model_name == MODEL_NAME,
                                                ModelVersions.version == MODEL_VERSION)).first()
    if mv is None:
        mv = ModelVersions(model_name=MODEL_NAME, model_type="sentiment_topic", version=MODEL_VERSION,
                           framework="rules", is_active=True,
                           evaluation_metrics="Rule-based baseline: sentiment lexicon with negation + topic keywords")
        db.add(mv)
        db.flush()
    return mv


def _aggregate(items: list[dict]):
    """One answer box may hold several comments: majority sentiment (ties -> most confident), union of topics."""
    real = [c for c in items if not c["is_none"]]
    if not real:
        return "neutral", 0.9, []
    votes = Counter(c["sentiment"] for c in real)
    best = max(votes.values())
    label = next(c["sentiment"] for c in sorted(real, key=lambda c: -c["confidence"]) if votes[c["sentiment"]] == best)
    topics = {}
    for c in real:
        for t in c["topics"]:
            topics[t["label"]] = max(topics.get(t["label"], 0), t["confidence"])
    return label, max(c["confidence"] for c in real if c["sentiment"] == label), list(topics.items())


def save_run(db: Session, survey, result: dict, user_id: int | None) -> SurveyAnalysisRuns:
    """Stores the numbers behind a report (so it can be reproduced) and the per-comment NLP results."""
    mv = _model_version(db)
    now = dt.datetime.now(dt.timezone.utc)
    run = SurveyAnalysisRuns(
        university_id=survey.university_id, survey_id=survey.id, semester_id=survey.semester_id, scope_type="survey",
        model_version_id=mv.id, status="completed", enrolled_count=result["enrolled"], response_count=result["responses"],
        response_rate=result["response_rate"], overall_score=result["overall"],
        executive_summary=result["executive_summary"], started_at=now, finished_at=now, requested_by=user_id,
        open_ended_summary={q["text"]: {"count": q["count"], "themes": q["themes"]} for q in result["open_questions"]})
    db.add(run)
    db.flush()
    low = result["thresholds"]["low_below"]
    for s in result["sections"]:
        for x in s["questions"]:
            db.add(SurveyQuestionStats(
                analysis_run_id=run.id, question_id=x["id"], response_count=x["answered"], mean_score=x["mean"],
                std_dev=x["std_dev"], positive_pct=x["positive_pct"], neutral_pct=x["neutral_pct"],
                negative_pct=x["negative_pct"], satisfaction_pct=x["satisfaction"], rating_band=x["band"],
                distribution={o["text"]: o["count"] for o in x["options"]},
                meets_target=(x["satisfaction"] >= low) if x["satisfaction"] is not None else None))
    comments = [c for q in result["open_questions"] for c in q["all_comments"]]   # including "لا يوجد"
    feedback_ids = db.scalars(select(Feedback.id).where(Feedback.survey_id == survey.id)).all()
    if feedback_ids:  # re-running replaces the previous results of the same model
        db.execute(delete(SentimentResults).where(SentimentResults.feedback_id.in_(feedback_ids),
                                                  SentimentResults.model_version_id == mv.id))
        db.execute(delete(TopicResults).where(TopicResults.feedback_id.in_(feedback_ids),
                                              TopicResults.model_version_id == mv.id))
    by_feedback = {}
    for c in comments:
        if c["feedback_id"]:
            by_feedback.setdefault(c["feedback_id"], []).append(c)
    for fid, items in by_feedback.items():
        label, conf, topics = _aggregate(items)
        db.add(SentimentResults(feedback_id=fid, model_version_id=mv.id, sentiment_label=label,
                                confidence=conf, analyzed_at=now))
        for t, tc in topics:
            db.add(TopicResults(feedback_id=fid, model_version_id=mv.id, topic_label=t, confidence=tc, analyzed_at=now))
    db.commit()
    return run


def public(result: dict) -> dict:
    """The result without internal fields (safe to send to the browser)."""
    out = {**result, "open_questions": [{k: v for k, v in q.items() if k != "all_comments"}
                                        for q in result["open_questions"]]}
    for q in out["open_questions"]:
        q["comments"] = [{k: v for k, v in c.items() if k not in ("answer_id", "feedback_id")} for c in q["comments"]]
    return out
