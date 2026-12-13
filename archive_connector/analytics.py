import re
import unicodedata
from collections import defaultdict

from archive_connector.models import NormalizedMatch, PlayerArchiveProfile, PlayerMatchSnapshot


def _normalize_name(value: str) -> str:
    raw = unicodedata.normalize("NFKD", value or "")
    raw = "".join(char for char in raw if not unicodedata.combining(char)).casefold()
    raw = raw.translate(str.maketrans({"ł": "l", "ø": "o", "đ": "d", "ß": "ss"}))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", raw).split())


def _tour_group(tour: str) -> str:
    value = tour.casefold()
    if "wta" in value:
        return "WTA"
    if "atp" in value or "challenger" in value or "qualif" in value:
        return "ATP"
    return tour or "Unknown"


def _identity(match: NormalizedMatch, player: PlayerMatchSnapshot) -> tuple[str, str]:
    group = _tour_group(match.tour)
    if player.archive_player_id:
        return group, f"{group}:id:{player.archive_player_id}"
    return group, f"{group}:name:{_normalize_name(player.name)}"


def _empty_segment() -> dict:
    return {
        "matches": 0,
        "wins": 0,
        "losses": 0,
        "duration_total": 0.0,
        "duration_matches": 0,
        "stat_totals": defaultdict(float),
        "stat_counts": defaultdict(int),
    }


def _empty_bucket(match: NormalizedMatch, player: PlayerMatchSnapshot) -> dict:
    return {
        "identity_key": _identity(match, player)[1],
        "tour_group": _tour_group(match.tour),
        "name": player.name,
        "archive_player_id": player.archive_player_id,
        "country_code": player.country_code,
        "handedness": player.handedness,
        "height_cm": player.height_cm,
        "latest_age": player.age_at_match,
        "latest_ranking": player.ranking,
        "latest_ranking_points": player.ranking_points,
        "first_match_date": match.match_date,
        "last_match_date": match.match_date,
        "match_count": 0,
        "wins": 0,
        "losses": 0,
        "form": [],
        "surface": defaultdict(_empty_segment),
        "season": defaultdict(_empty_segment),
        "competitions": defaultdict(int),
        "provider_counts": defaultdict(int),
        "commercial_flags": [],
        "duration_total": 0.0,
        "duration_matches": 0,
        "stat_totals": defaultdict(float),
        "stat_counts": defaultdict(int),
    }


def _accumulate_match_metrics(
    aggregate: dict,
    match: NormalizedMatch,
    player: PlayerMatchSnapshot,
) -> None:
    if match.duration_minutes is not None:
        aggregate["duration_total"] += match.duration_minutes
        aggregate["duration_matches"] += 1
    for metric, value in player.stats.items():
        aggregate["stat_totals"][metric] += value
        aggregate["stat_counts"][metric] += 1


def _update_profile(
    bucket: dict,
    match: NormalizedMatch,
    player: PlayerMatchSnapshot,
    won: bool,
) -> None:
    bucket["match_count"] += 1
    bucket["wins" if won else "losses"] += 1
    bucket["form"].append((match.match_date, "W" if won else "L"))

    if match.match_date < bucket["first_match_date"]:
        bucket["first_match_date"] = match.match_date
    if match.match_date >= bucket["last_match_date"]:
        bucket["last_match_date"] = match.match_date
        bucket["name"] = player.name
        for key in ("country_code", "handedness", "height_cm", "latest_age"):
            source_key = "age_at_match" if key == "latest_age" else key
            value = getattr(player, source_key)
            if value is not None:
                bucket[key] = value
        if player.ranking is not None:
            bucket["latest_ranking"] = player.ranking
        if player.ranking_points is not None:
            bucket["latest_ranking_points"] = player.ranking_points

    surface = match.surface.strip() or "Unknown"
    surface_record = bucket["surface"][surface]
    surface_record["matches"] += 1
    surface_record["wins" if won else "losses"] += 1

    season_record = bucket["season"][str(match.match_date.year)]
    season_record["matches"] += 1
    season_record["wins" if won else "losses"] += 1

    _accumulate_match_metrics(bucket, match, player)
    _accumulate_match_metrics(surface_record, match, player)
    _accumulate_match_metrics(season_record, match, player)

    bucket["competitions"][match.tour] += 1
    bucket["provider_counts"][match.source_provider] += 1
    bucket["commercial_flags"].append(match.commercial_publication_allowed)


def _percent(wins: int, matches: int) -> float:
    return round(wins / matches * 100, 2) if matches else 0.0


def _profile_metrics(aggregate: dict) -> dict[str, float]:
    totals = aggregate["stat_totals"]
    counts = aggregate["stat_counts"]
    metrics: dict[str, float] = {}

    for stat, label in (
        ("aces", "aces_per_match"),
        ("double_faults", "double_faults_per_match"),
        ("winners", "winners_per_match"),
        ("unforced_errors", "unforced_errors_per_match"),
        ("total_points_won", "total_points_won_per_match"),
        ("return_points_won", "return_points_won_per_match"),
        ("break_points_created", "break_points_created_per_match"),
        ("break_points_won", "break_points_won_per_match"),
    ):
        count = counts.get(stat, 0)
        if count:
            metrics[label] = round(totals[stat] / count, 2)

    # These are available only in the richer match-stat exports (mostly WTA
    # advanced charting). Values are averaged over matches that contain them.
    for stat, label in (
        ("average_rally_length", "average_rally_length"),
        ("longest_rally", "average_longest_rally"),
        ("net_approaches", "net_approaches_per_match"),
        ("successful_net_approaches", "successful_net_approaches_per_match"),
        ("return_winners", "return_winners_per_match"),
        ("winners_backhand", "winners_backhand_per_match"),
        ("winners_forehand", "winners_forehand_per_match"),
        ("winners_volley", "winners_volley_per_match"),
        ("unforced_errors_backhand", "unforced_errors_backhand_per_match"),
        ("unforced_errors_forehand", "unforced_errors_forehand_per_match"),
        ("smashes", "smashes_per_match"),
        ("drop_shots", "drop_shots_per_match"),
        ("service_winners", "service_winners_per_match"),
    ):
        count = counts.get(stat, 0)
        if count:
            metrics[label] = round(totals[stat] / count, 2)

    for stat, label in (
        ("net_success_rate_pct", "average_net_success_rate_pct"),
        ("rally_0_4_shots_win_pct", "average_rally_0_4_shots_win_pct"),
        ("rally_5_8_shots_win_pct", "average_rally_5_8_shots_win_pct"),
        ("rally_9_plus_shots_win_pct", "average_rally_9_plus_shots_win_pct"),
        ("rallies_20_plus_win_pct", "average_rallies_20_plus_win_pct"),
    ):
        count = counts.get(stat, 0)
        if count:
            metrics[label] = round(totals[stat] / count, 2)

        count = counts.get(stat, 0)
        if count:
            metrics[label] = round(totals[stat] / count, 2)

    def ratio(label: str, numerator: str, denominator: str) -> None:
        # A missing numerator is not the same as a measured value of zero.
        # This matters for legacy archives that contain service games played
        # but do not expose service games won.
        top, bottom = totals.get(numerator), totals.get(denominator)
        if top is not None and bottom is not None and bottom > 0:
            metrics[label] = round(top / bottom * 100, 2)

    ratio("first_serve_in_pct", "first_serves_in", "service_points_played")
    ratio("first_serve_points_won_pct", "first_serve_points_won", "first_serves_in")

    second_serve_attempts = (
        totals.get("service_points_played", 0.0) - totals.get("first_serves_in", 0.0)
    )
    if second_serve_attempts > 0:
        second_serve_won = totals.get("second_serve_points_won")
        if second_serve_won is None:
            service_won = totals.get("service_points_won")
            first_won = totals.get("first_serve_points_won")
            second_serve_won = (
                max(0.0, service_won - first_won)
                if service_won is not None and first_won is not None else None
            )
        if second_serve_won is not None:
            metrics["second_serve_points_won_pct"] = round(
                second_serve_won / second_serve_attempts * 100, 2
            )

    service_points_won = totals.get("service_points_won")
    if service_points_won is None:
        first_won = totals.get("first_serve_points_won")
        second_won = totals.get("second_serve_points_won")
        if first_won is not None and second_won is not None:
            service_points_won = first_won + second_won
    service_points = totals.get("service_points_played", 0.0)
    if service_points_won is not None and service_points > 0:
        metrics["service_points_won_pct"] = round(service_points_won / service_points * 100, 2)

    ratio("break_points_saved_pct", "break_points_saved", "break_points_faced")
    ratio("service_games_won_pct", "service_games_won", "service_games_played")
    ratio("return_games_won_pct", "return_games_won", "return_games_played")

    for stat, label in (
        ("aces", "aces_per_service_game"),
        ("double_faults", "double_faults_per_service_game"),
    ):
        service_games = totals.get("service_games_played", 0.0)
        if service_games > 0 and stat in totals:
            metrics[label] = round(totals[stat] / service_games, 3)

    if aggregate["duration_matches"]:
        metrics["average_match_duration_minutes"] = round(
            aggregate["duration_total"] / aggregate["duration_matches"], 2
        )
    return metrics


def _record_summary(segment: dict) -> dict[str, int | float]:
    return {
        "matches": segment["matches"],
        "wins": segment["wins"],
        "losses": segment["losses"],
        "win_percentage": _percent(segment["wins"], segment["matches"]),
    }


def build_player_profiles(matches: list[NormalizedMatch]) -> list[PlayerArchiveProfile]:
    """Aggregate form, surface splits, seasons, rankings and detailed match metrics.

    ATP and Challenger participants share the ATP player universe when the
    underlying archive ID is the same. Exact IDs are preferred over names.
    """
    buckets: dict[str, dict] = {}
    seen_matches: set[tuple[str, ...]] = set()

    ordered_matches = sorted(
        matches,
        key=lambda item: (item.match_date, item.archive_file, item.archive_row_number),
    )
    for match in ordered_matches:
        participants = (
            (match.player_a_data, match.player_a),
            (match.player_b_data, match.player_b),
        )
        if not match.winner:
            continue
        winner_key = _normalize_name(match.winner)
        participant_keys = [_normalize_name(name) for _, name in participants]
        if winner_key not in participant_keys:
            continue

        match_identity = (
            match.match_date.isoformat(),
            _tour_group(match.tour),
            _normalize_name(match.tournament),
            *sorted(participant_keys),
            _normalize_name(match.score),
        )
        if match_identity in seen_matches:
            continue
        seen_matches.add(match_identity)

        for snapshot, name in participants:
            if snapshot is None:
                snapshot = PlayerMatchSnapshot(name=name)
            _, identity_key = _identity(match, snapshot)
            bucket = buckets.get(identity_key)
            if bucket is None:
                bucket = _empty_bucket(match, snapshot)
                buckets[identity_key] = bucket
            won = _normalize_name(name) == winner_key
            _update_profile(bucket, match, snapshot, won)

    profiles: list[PlayerArchiveProfile] = []
    for identity_key, bucket in buckets.items():
        surface_records = {
            key: _record_summary(value)
            for key, value in sorted(bucket["surface"].items())
        }
        season_records = {
            key: _record_summary(value)
            for key, value in sorted(bucket["season"].items())
        }
        surface_metrics = {
            key: _profile_metrics(value)
            for key, value in sorted(bucket["surface"].items())
        }
        season_metrics = {
            key: _profile_metrics(value)
            for key, value in sorted(bucket["season"].items())
        }
        form = [result for _, result in sorted(bucket["form"], reverse=True)[:10]]
        profiles.append(
            PlayerArchiveProfile(
                identity_key=identity_key,
                tour_group=bucket["tour_group"],
                name=bucket["name"],
                archive_player_id=bucket["archive_player_id"],
                country_code=bucket["country_code"],
                handedness=bucket["handedness"],
                height_cm=bucket["height_cm"],
                latest_age=bucket["latest_age"],
                latest_ranking=bucket["latest_ranking"],
                latest_ranking_points=bucket["latest_ranking_points"],
                first_match_date=bucket["first_match_date"],
                last_match_date=bucket["last_match_date"],
                match_count=bucket["match_count"],
                wins=bucket["wins"],
                losses=bucket["losses"],
                win_percentage=_percent(bucket["wins"], bucket["match_count"]),
                form_last_10=form,
                surface_records=surface_records,
                season_records=season_records,
                surface_metrics=surface_metrics,
                season_metrics=season_metrics,
                competitions=dict(sorted(bucket["competitions"].items())),
                metrics=_profile_metrics(bucket),
                source_providers=dict(sorted(bucket["provider_counts"].items())),
                commercial_publication_allowed=(
                    bool(bucket["commercial_flags"]) and all(bucket["commercial_flags"])
                ),
            )
        )
    return sorted(profiles, key=lambda item: (-item.match_count, item.name.casefold()))
