from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from app.ai.provider import (
    SuggestedTaskItem,
    SuggestionsResponse,
    SummaryPeriod,
    SummaryResponse,
    TaskParseResponse,
)
from app.ml.predictor import predict_task_priority
from app.models import Profile, Project, Task, TaskPriority
from app.services.planner import build_daily_plan, resolve_timezone

TONE_PREFIX: dict[str, str] = {
    "calm": "Keep your pace steady today.",
    "direct": "Focus on the highest-leverage items first.",
    "encouraging": "You're building great momentum—here's a clear next step.",
}


class RulesProvider:
    """Deterministic fallback when Sarvam is unavailable."""

    def generate_suggestions(
        self, *, profile: Profile, tasks: list[Task]
    ) -> SuggestionsResponse:
        active = [t for t in tasks if t.status != "done"]
        done = [t for t in tasks if t.status == "done"]
        tone_note = TONE_PREFIX.get(profile.coaching_tone, TONE_PREFIX["calm"])

        total_est = sum(t.estimated_minutes or 30 for t in active)
        cap = max(60, profile.daily_capacity_minutes)
        if total_est > cap:
            summary_note = (
                f"{tone_note} Your active queue ({total_est}m) exceeds your "
                f"{cap}m daily capacity—consider deferring lower-priority items."
            )
        elif not active:
            summary_note = (
                f"{tone_note} Your queue is clear ({len(done)} completed). "
                "Add a small planning or review block."
            )
        else:
            summary_note = (
                f"{tone_note} You have {len(active)} active tasks ({total_est}m total), "
                f"fitting comfortably within your {cap}m capacity."
            )

        suggestions: list[SuggestedTaskItem] = []

        # 1. Suggest breaking down any oversized task
        oversized = [
            t
            for t in active
            if (t.estimated_minutes or 30) > max(45, profile.session_minutes)
        ]
        if oversized:
            top = oversized[0]
            suggestions.append(
                SuggestedTaskItem(
                    title=f"Outline first {profile.session_minutes}m milestone for: {top.title}"[
                        :255
                    ],
                    estimated_minutes=min(45, profile.session_minutes),
                    priority="high",
                    reason="Breaks an oversized task into a single focus block.",
                )
            )

        # 2. Suggest a goal-aligned block if goals exist
        if profile.goals:
            goal = profile.goals[0]
            suggestions.append(
                SuggestedTaskItem(
                    title=f"Advance goal: {goal}"[:255],
                    estimated_minutes=profile.session_minutes or 25,
                    priority="high",
                    reason="Directly aligned with your primary profile goal.",
                )
            )

        # 3. Suggest a quick triage/wrap-up block
        suggestions.append(
            SuggestedTaskItem(
                title="15m backlog triage & tomorrow prep",
                estimated_minutes=15,
                priority="low",
                reason="Keeps your Today plan realistic and overload-free.",
            )
        )

        # Ensure 3 suggestions
        if len(suggestions) < 3:
            suggestions.append(
                SuggestedTaskItem(
                    title="Deep focus block during energy peak",
                    estimated_minutes=profile.session_minutes or 25,
                    priority="medium",
                    reason=f"Scheduled to match your {profile.energy_peak} energy peak.",
                )
            )

        return SuggestionsResponse(
            summary_note=summary_note,
            suggestions=suggestions[:3],
            source="rules",
        )

    def generate_summary(
        self, *, profile: Profile, tasks: list[Task], period: SummaryPeriod
    ) -> SummaryResponse:
        done = [t for t in tasks if t.status == "done"]
        active = [t for t in tasks if t.status != "done"]
        high_open = [t for t in active if t.priority in ("high", "urgent")]

        done_mins = sum(t.estimated_minutes or 30 for t in done)
        period_label = "Today's" if period == "day" else "This week's"
        tone_note = TONE_PREFIX.get(profile.coaching_tone, TONE_PREFIX["calm"])

        headline = (
            f"{period_label} snapshot: {len(done)} tasks completed "
            f"(~{done_mins}m), {len(active)} remaining. {tone_note}"
        )

        highlights = [
            f"Completed {len(done)} task(s) across your workspace.",
            f"{len(high_open)} high/urgent task(s) currently in queue."
            if high_open
            else "No urgent backlog bottlenecks right now.",
        ]
        if profile.focus_categories:
            highlights.append(
                f"Active focus areas: {', '.join(profile.focus_categories[:3])}."
            )

        next_steps: list[str] = []
        if high_open:
            next_steps.append(
                f"Start with '{high_open[0].title}' during your {profile.energy_peak} peak."
            )
        elif active:
            next_steps.append(
                f"Pick '{active[0].title}' as your next {profile.session_minutes}m block."
            )
        else:
            next_steps.append("Add 1-2 starter tasks for your next work session.")
        next_steps.append(
            "Review estimated vs actual times in Insights to sharpen future plans."
        )

        return SummaryResponse(
            period=period,
            headline=headline,
            highlights=highlights,
            next_steps=next_steps,
            source="rules",
        )

    def parse_task(self, *, text: str) -> TaskParseResponse:
        raw = text.strip()
        lowered = raw.lower()

        # Priority extraction
        priority: TaskPriority = "medium"
        if any(w in lowered for w in ("urgent", "asap", "immediately", "critical")):
            priority = "urgent"
        elif any(w in lowered for w in ("high priority", "important", "must", "p1")):
            priority = "high"
        elif any(
            w in lowered for w in ("low priority", "whenever", "someday", "minor")
        ):
            priority = "low"

        # Duration extraction (e.g. "45m", "45 min", "2h", "1.5 hours")
        estimated_minutes: int | None = None
        min_match = re.search(r"\b(\d{1,3})\s*(?:m|min|mins|minutes?)\b", lowered)
        hr_match = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:h|hr|hrs|hours?)\b", lowered)
        if min_match:
            estimated_minutes = max(5, min(1440, int(min_match.group(1))))
        elif hr_match:
            estimated_minutes = max(5, min(1440, int(float(hr_match.group(1)) * 60)))

        # Relative due date
        due_date: datetime | None = None
        now = datetime.now(UTC)
        if "today" in lowered:
            due_date = now.replace(hour=17, minute=0, second=0, microsecond=0)
        elif "tomorrow" in lowered:
            due_date = (now + timedelta(days=1)).replace(
                hour=17, minute=0, second=0, microsecond=0
            )
        elif "next week" in lowered:
            due_date = (now + timedelta(days=7)).replace(
                hour=17, minute=0, second=0, microsecond=0
            )

        # Clean title
        title = re.sub(
            r"^\s*(?:please\s+)?(?:(?:add|create|make)\s+(?:a\s+)?(?:new\s+)?task\s*(?:to\s*)?|remind me to\s+|(?:ek\s+)?task\s+(?:bana(?:o)?|add(?:\s+karo)?)\s*|काम\s+(?:बनाओ|जोड़ो?)\s*)",
            "",
            raw,
            flags=re.IGNORECASE,
        )
        title = re.sub(
            r"\b(?:urgent|asap|high priority|low priority|today|tomorrow|next week)\b",
            "",
            title,
            flags=re.IGNORECASE,
        )
        title = re.sub(
            r"\b\d+(?:\.\d+)?\s*(?:m|min|mins|minutes?|h|hr|hrs|hours?)\b",
            "",
            title,
            flags=re.IGNORECASE,
        )
        title = re.sub(r"\s+", " ", title).strip(" ,.-")
        if not title:
            title = raw[:255]

        return TaskParseResponse(
            title=title[:255],
            estimated_minutes=estimated_minutes,
            priority=priority,
            due_date=due_date,
            source="rules",
        )

    def parse_voice_command(
        self,
        *,
        profile: Profile,
        tasks: list[Task],
        transcript: str,
        lang: str,
    ) -> dict[str, object]:
        del profile
        raw = transcript.strip()
        lowered = raw.lower()
        is_hi = lang.strip().lower().startswith("hi")
        active = [t for t in tasks if t.status != "done"]

        def result(
            reply_text: str,
            actions: list[dict[str, object]] | None = None,
            **extra: object,
        ) -> dict[str, object]:
            return {
                "reply_text": reply_text,
                "source": "rules",
                "actions": actions or [],
                **extra,
            }

        def match_task(candidates: list[Task]) -> Task | None:
            explicit_matches = [
                task for task in candidates if task.title.strip().lower() in lowered
            ]
            if len(explicit_matches) == 1:
                return explicit_matches[0]

            stop_words = {
                "task",
                "please",
                "complete",
                "finish",
                "mark",
                "done",
                "start",
                "begin",
                "update",
                "change",
                "edit",
                "priority",
                "the",
                "this",
                "that",
                "it",
                "my",
                "for",
                "to",
            }
            spoken_words = {
                word
                for word in re.findall(r"[a-z0-9]+", lowered)
                if len(word) > 2 and word not in stop_words
            }
            matches: list[tuple[int, Task]] = []
            for task in candidates:
                title_words = {
                    word
                    for word in re.findall(r"[a-z0-9]+", task.title.lower())
                    if len(word) > 2
                }
                overlap = len(title_words & spoken_words)
                if overlap:
                    matches.append((overlap, task))
            if matches:
                highest_score = max(score for score, _task in matches)
                best_matches = [
                    task for score, task in matches if score == highest_score
                ]
                if len(best_matches) == 1:
                    return best_matches[0]

            if len(candidates) == 1 and any(
                phrase in lowered
                for phrase in (
                    "next task",
                    "first task",
                    "this task",
                    "that task",
                    "it",
                    "yeh",
                    "isko",
                )
            ):
                return candidates[0]
            return None

        if any(
            word in lowered
            for word in ("delete", "remove", "हटा", "मिटा", "सब हट", "delete all")
        ):
            return result(
                "I won't delete anything without a separate confirmation. No changes were made."
                if not is_hi
                else "बिना पुष्टि के मैं कुछ नहीं हटाऊँगा। कोई बदलाव नहीं किया गया।",
                confirmation_required=True,
            )

        if any(
            phrase in lowered
            for phrase in (
                "help me complete",
                "help me finish",
                "help me make progress",
                "how to complete",
                "how do i complete",
                "how should i",
                "madad",
            )
        ):
            target = match_task(active)
            if target is not None:
                est = target.estimated_minutes or profile.session_minutes or 25
                block_len = min(est, profile.session_minutes or 25)
                reply = (
                    f"'{target.title}' ({target.priority}, ~{est}m) ko {block_len}m ke pehle focus block se shuru karein."
                    if is_hi
                    else f"Start '{target.title}' ({target.priority}, ~{est}m) with a focused {block_len}m first step during your {profile.energy_peak} peak."
                )
                return result(reply)
            return result(
                "Pick your highest-priority active task and run one focused block first."
                if not is_hi
                else "सबसे ज़रूरी सक्रिय काम चुनकर एक छोटा फोकस ब्लॉक शुरू करें।",
            )

        if any(
            phrase in lowered
            for phrase in (
                "auto-allot",
                "auto allot",
                "auto-schedule",
                "auto schedule",
                "allot",
                "allocate",
                "assign task",
                "assign my task",
                "prioritize",
                "prioritise",
                "schedule my",
                "organize my",
                "plan my afternoon",
                "kaam allot",
                "task allot",
                "khud se",
                "baant",
            )
        ):
            return result(
                "I'll analyze your capacity and auto-allot your tasks."
                if not is_hi
                else "मैं आपकी क्षमता के अनुसार आपके काम खुद से आवंटित कर रहा हूँ।",
                [{"type": "auto_allot", "instruction": raw}],
            )

        if "protect" in lowered and any(
            word in lowered for word in ("deep work", "focus", "block")
        ):
            parsed_focus = self.parse_task(text=raw)
            est = parsed_focus.estimated_minutes or max(
                60, (profile.session_minutes or 25) * 2
            )
            due_dt = parsed_focus.due_date or datetime.now(UTC).replace(
                hour=17, minute=0, second=0, microsecond=0
            )
            title = "Protected deep work block"
            if is_hi:
                reply = f"मैंने {est} मिनट का डीप वर्क ब्लॉक सुरक्षित कर दिया है।"
            else:
                reply = f"Protected a {est}m deep work block and updated your plan."
            return result(
                reply,
                [
                    {
                        "type": "create_task",
                        "title": title,
                        "priority": "high",
                        "estimated_minutes": est,
                        "due_date": due_dt.isoformat(),
                    },
                    {"type": "plan_day"},
                ],
            )

        if any(
            phrase in lowered
            for phrase in (
                "list tasks",
                "show tasks",
                "my tasks",
                "what tasks",
                "tasks dikha",
                "kaam dikha",
                "मेरे काम",
                "कार्य दिखा",
                "काम दिखा",
            )
        ):
            return result(
                f"You have {len(active)} active task(s)."
                if not is_hi
                else f"आपके {len(active)} सक्रिय काम हैं।",
                [{"type": "list_tasks"}],
            )

        if any(
            phrase in lowered
            for phrase in (
                "summary",
                "summarize",
                "daily review",
                "weekly review",
                "मेरा सारांश",
                "सारांश",
            )
        ):
            return result(
                "I'll summarize your tasks."
                if not is_hi
                else "मैं आपके कामों का सारांश दे रहा हूँ।",
                [{"type": "summary"}],
            )

        if any(
            phrase in lowered
            for phrase in (
                "plan my day",
                "plan today",
                "today's plan",
                "schedule my day",
                "आज का प्लान",
                "दिन की योजना",
                "mera din plan",
            )
        ):
            return result(
                "I'll prepare today's plan."
                if not is_hi
                else "मैं आज का प्लान तैयार कर रहा हूँ।",
                [{"type": "plan_day"}],
            )

        if any(
            word in lowered
            for word in ("complete", "finish", "mark done", "पूरा", "खत्म", "हो गया")
        ):
            target = match_task(active)
            if target is not None:
                reply = (
                    f"'{target.title}' पूरा कर दिया गया है।"
                    if is_hi
                    else f"Marked '{target.title}' as complete."
                )
                return {
                    "reply_text": reply,
                    "source": "rules",
                    "actions": [
                        {
                            "type": "complete_task",
                            "task_id": str(target.id),
                            "title_match": target.title,
                        }
                    ],
                }
            return result(
                "Which active task should I complete?"
                if not is_hi
                else "कौन सा सक्रिय काम पूरा करूँ?",
            )

        if any(word in lowered for word in ("start", "begin", "resume", "शुरू")):
            todo_tasks = [t for t in active if t.status == "todo"] or active
            target = match_task(todo_tasks)
            if target is not None:
                reply = (
                    f"'{target.title}' शुरू कर दिया गया है।"
                    if is_hi
                    else f"Started '{target.title}'."
                )
                return {
                    "reply_text": reply,
                    "source": "rules",
                    "actions": [
                        {
                            "type": "start_task",
                            "task_id": str(target.id),
                            "title_match": target.title,
                        }
                    ],
                }
            return result(
                "Which task should I start?" if not is_hi else "कौन सा काम शुरू करूँ?",
            )

        if any(word in lowered for word in ("update", "change", "edit", "बदल")):
            target = match_task(active)
            priorities = {
                "urgent": ("urgent", "asap", "तुरंत"),
                "high": ("high", "उच्च"),
                "medium": ("medium", "मध्यम"),
                "low": ("low", "कम"),
            }
            requested_priority = next(
                (
                    priority
                    for priority, keywords in priorities.items()
                    if any(keyword in lowered for keyword in keywords)
                ),
                None,
            )
            if target is not None and requested_priority is not None:
                return result(
                    f"I'll update '{target.title}' to {requested_priority} priority."
                    if not is_hi
                    else f"मैं '{target.title}' की प्राथमिकता {requested_priority} कर रहा हूँ।",
                    [
                        {
                            "type": "update_task",
                            "task_id": str(target.id),
                            "title_match": target.title,
                            "priority": requested_priority,
                        }
                    ],
                )
            return result(
                "Which task and field should I update?"
                if not is_hi
                else "कौन सा काम और कौन सी जानकारी बदलनी है?",
            )

        explicit_create = re.search(
            r"\b(?:add|create|make)\s+(?:a\s+)?(?:new\s+)?task\b"
            r"|\bnew task\b|\btask add\b|\btask bana\b|\bremind me to\b|\bi\s+(?:have|need)\s+to\b|\bgotta\b|काम जोड़|कार्य जोड़|काम बनाओ|कार्य बनाओ",
            lowered,
        )
        if explicit_create:
            parsed = self.parse_task(text=raw)
            return result(
                f"I'll add '{parsed.title}'."
                if not is_hi
                else f"मैं '{parsed.title}' जोड़ रहा हूँ।",
                [
                    {
                        "type": "create_task",
                        "title": parsed.title,
                        "priority": parsed.priority,
                        "estimated_minutes": parsed.estimated_minutes,
                        "due_date": parsed.due_date.isoformat()
                        if parsed.due_date
                        else None,
                    }
                ],
            )

        if re.fullmatch(r"(?:hi+|hello+|hey+|namaste|good\s*(?:morning|afternoon|evening))(?:\s+ji)?[!.?]*", lowered):
            return result(
                "At your service. Want me to check your tasks, plan your day, or add something new?"
                if not is_hi
                else "जी, बताइए। क्या मैं आपके टास्क देखूँ, दिन का प्लान बनाऊँ, या कोई नया काम जोड़ूँ?",
            )

        return result(
            "I'm ready whenever you are — you can ask me to add, list, update, or complete a task, or plan your day."
            if not is_hi
            else "मैं समझ नहीं पाया। कोई बदलाव नहीं किया गया। आप मुझसे कोई काम जोड़ने, देखने, अपडेट करने, पूरा करने या दिन का प्लान बनाने को कह सकते हैं।",
        )
