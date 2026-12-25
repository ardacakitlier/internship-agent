"""The companies that every search reads.

Each had jobs in Warsaw, or remote ones in Poland, when it was added (December 2026), and offers a
way to read them that needs no key and is meant for programs. `docs/sources.md` says which others
were looked at and why they are not here. Students add their own under `extra_boards` in
private/profile.yaml.
"""

from ..profile import Board

DEFAULT_BOARDS: tuple[Board, ...] = tuple(
    Board(provider=provider, token=token, company=company)  # type: ignore[arg-type]
    for provider, token, company in (
        ("amazon", "POL", "Amazon"),
        ("ashby", "brainly", "Brainly"),
        ("ashby", "docplanner", "Docplanner"),
        ("ashby", "elevenlabs", "ElevenLabs"),
        ("ashby", "hostinger", "Hostinger"),
        ("ashby", "iceye", "ICEYE"),
        ("ashby", "n8n", "n8n"),
        ("ashby", "openai", "OpenAI"),
        ("ashby", "snowflake", "Snowflake"),
        ("ashby", "zowie", "Zowie"),
        ("greenhouse", "appsflyer", "AppsFlyer"),
        ("greenhouse", "asana", "Asana"),
        ("greenhouse", "boxinc", "Box"),
        ("greenhouse", "datadog", "Datadog"),
        ("greenhouse", "elastic", "Elastic"),
        ("greenhouse", "gitlab", "GitLab"),
        ("greenhouse", "graphcore", "Graphcore"),
        ("greenhouse", "hellofresh", "HelloFresh"),
        ("greenhouse", "lyft", "Lyft"),
        ("greenhouse", "mongodb", "MongoDB"),
        ("greenhouse", "nebius", "Nebius"),
        ("greenhouse", "okta", "Okta"),
        ("greenhouse", "okx", "OKX"),
        ("greenhouse", "point72", "Point72"),
        ("greenhouse", "purestorage", "Pure Storage"),
        ("greenhouse", "qualtrics", "Qualtrics"),
        ("greenhouse", "rtbhouse", "RTB House"),
        ("greenhouse", "squarepointcapital", "Squarepoint Capital"),
        ("greenhouse", "stripe", "Stripe"),
        ("greenhouse", "sumup", "SumUp"),
        ("greenhouse", "tenstorrent", "Tenstorrent"),
        ("greenhouse", "wolt", "Wolt"),
        ("lever", "palantir", "Palantir"),
        ("lever", "veeva", "Veeva"),
        ("microsoft", "Poland", "Microsoft"),
        ("smartrecruiters", "AECOM2", "AECOM"),
        ("smartrecruiters", "BoschGroup", "Bosch"),
        ("smartrecruiters", "CDPROJEKTRED", "CD PROJEKT RED"),
        ("smartrecruiters", "DeliveryHero", "Delivery Hero"),
        ("smartrecruiters", "Devoteam", "Devoteam"),
        ("smartrecruiters", "Endava", "Endava"),
        ("smartrecruiters", "HMGroup", "H&M Group"),
        ("smartrecruiters", "InPost", "InPost"),
        ("smartrecruiters", "Nagarro1", "Nagarro"),
        ("smartrecruiters", "Netcompany1", "Netcompany"),
        ("smartrecruiters", "NielsenIQ", "NielsenIQ"),
        ("smartrecruiters", "PeopleCanFly", "People Can Fly"),
        ("smartrecruiters", "SGS", "SGS"),
        ("smartrecruiters", "SigmaSoftware2", "Sigma Software"),
        ("successfactors", "careers.allegro.eu", "Allegro"),
        ("successfactors", "careers.ey.com", "EY"),
        ("workable", "netguru", "Netguru"),
    )
)
