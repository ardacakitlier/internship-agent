import httpx

from internship_agent.assistant import AssistantError
from internship_agent.pipeline import MAX_FAILURES_IN_A_ROW, search
from internship_agent.sources import SourceError
from internship_agent.sources.career_boards import PartialResult


class Source:
    name = "fake"

    def __init__(self, *jobs, error: Exception | None = None) -> None:
        self.jobs, self.error = jobs, error

    def fetch(self, wanted):
        if self.error:
            raise self.error
        return [job for job in self.jobs if wanted(job)]


class Reader:
    def __init__(self, answer) -> None:
        self.answer, self.calls, self.known = answer, 0, {}

    def assess(self, job, profile):
        self.calls += 1
        result = self.answer(job)
        if isinstance(result, Exception):
            raise result
        self.known[job.model_dump_json()] = result
        return result

    def recall(self, job, profile):
        return self.known.get(job.model_dump_json())


class NoCommute:
    def minutes_to(self, target):
        return None


def run(sources, store, profile, reader):
    return search(sources, store, profile, reader, NoCommute(), lambda _: None)


def test_same_job_from_two_sites_is_offered_once(store, profile, make_job, make_assessment) -> None:
    first = make_job(source="a", url="https://a.example/1")
    second = make_job(source="b", url="https://b.example/9", title="PYTHON  intern")
    reader = Reader(lambda _: make_assessment())
    result = run([Source(first), Source(second)], store, profile, reader)
    assert (result.found, len(result.offers), reader.calls) == (1, 1, 1)


def test_second_day_brings_nothing_new(store, profile, make_job, make_assessment) -> None:
    reader = Reader(lambda _: make_assessment())
    for stored in run([Source(make_job())], store, profile, reader).offers:
        store.set_status(stored.id, "offered")
    again = run([Source(make_job())], store, profile, reader)
    assert (again.found, again.offers, reader.calls) == (0, [], 1)


def test_best_come_first_and_the_rest_wait(store, profile, make_job, make_assessment) -> None:
    profile.max_offers_per_day = 2
    jobs = [make_job(title=f"Intern {n}", description=str(n)) for n in (70, 90, 80)]
    reader = Reader(lambda job: make_assessment(skill_match=int(job.description)))
    first = run([Source(*jobs)], store, profile, reader)
    assert [o.decision.score for o in first.offers] == [90, 80]
    for stored in first.offers:
        store.set_status(stored.id, "offered")
    second = run([Source()], store, profile, reader)
    assert [o.decision.score for o in second.offers] == [70]
    assert reader.calls == 3, "a waiting job is not assessed twice"


def test_failing_sources_are_reported(store, profile, make_job, make_assessment) -> None:
    sources = [
        Source(error=SourceError("Adzuna: HTTP 500")),
        Source(error=PartialResult([make_job()], ["Down Inc"])),
        Source(error=httpx.ConnectError("https://secret.example/?key=1")),
    ]
    result = run(sources, store, profile, Reader(lambda _: make_assessment()))
    assert len(result.offers) == 1
    assert result.failed_sources == ["Adzuna: HTTP 500", "Down Inc", "fake (ConnectError)"]


def test_jobs_are_retried_after_an_ai_outage(store, profile, make_job, make_assessment) -> None:
    jobs = [make_job(title=f"Intern {n}") for n in range(6)]
    broken = Reader(lambda _: AssistantError("down"))
    result = run([Source(*jobs)], store, profile, broken)
    assert broken.calls == MAX_FAILURES_IN_A_ROW
    assert (result.not_assessed, result.assistant_error) == (6, "down")

    result = run([Source()], store, profile, Reader(lambda _: make_assessment()))
    assert len(result.offers) == profile.max_offers_per_day


def test_listings_without_company_are_told_apart_by_link(store, make_job) -> None:
    assert store.add_job(make_job(company="", url="https://x.example/1?utm=a"))
    assert store.add_job(make_job(company="", url="https://x.example/2"))
    assert not store.add_job(make_job(company="", url="https://x.example/1?utm=b"))
