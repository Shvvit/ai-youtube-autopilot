import pytest

from autopilot.agents.topics import TopicIdea, TopicScores, rank_topics, score_topic


def make_idea(title: str, interest: int, originality: int) -> TopicIdea:
    return TopicIdea(
        title=title,
        category="Science",
        hook="A surprising question worth answering.",
        concept="Explain one useful scientific idea with a clear example.",
        audience_fit="Viewers curious about everyday science.",
        scores=TopicScores(
            audience_interest=interest,
            retention_potential=8,
            originality=originality,
            fact_checkability=9,
            production_feasibility=8,
        ),
        scoring_rationale="Clear scope and good potential for a concise explanation.",
    )


def test_topic_score_uses_documented_weights() -> None:
    idea = make_idea("Why does ice float?", 10, 10)
    assert score_topic(idea) == 9.05


def test_topics_are_ranked_highest_first() -> None:
    lower = make_idea("How do clouds form?", 5, 5)
    higher = make_idea("Why does ice float?", 10, 10)
    ranked = rank_topics([lower, higher])
    assert ranked[0].idea.title == "Why does ice float?"
    assert ranked[0].score > ranked[1].score


def test_topic_scores_reject_values_outside_range() -> None:
    with pytest.raises(ValueError):
        TopicScores(
            audience_interest=11,
            retention_potential=8,
            originality=8,
            fact_checkability=8,
            production_feasibility=8,
        )
