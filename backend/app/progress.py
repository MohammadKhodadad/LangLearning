from collections.abc import Iterable

from .schemas import Lesson, Session, TaskProgress


def task_progress(lesson: Lesson, achieved: Iterable[str], replies: int) -> TaskProgress:
    goals = {objective.id for objective in lesson.objectives}
    done = len(goals.intersection(achieved))
    complete = bool(goals) and done == len(goals) and replies >= lesson.minimum_replies
    goal_fraction = done / len(goals) if goals else 0
    reply_fraction = min(replies / lesson.minimum_replies, 1)
    return TaskProgress(
        lesson_id=lesson.id, goals_done=done, goals_total=len(goals),
        accepted_replies=replies, minimum_replies=lesson.minimum_replies,
        percent=int(50 * (goal_fraction + reply_fraction)), complete=complete,
    )


def session_progress(session: Session) -> TaskProgress:
    # advance() accepts the attempt before generating the reply and incrementing turn.
    replies = sum(attempt.accepted for attempt in session.attempts)
    return task_progress(session.lesson, session.achieved, replies)
