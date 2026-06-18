import re
from rapidfuzz import fuzz

# FIFA World Cup 2026 teams (English broadcast names + common Vosk mis-hearings).
TEAMS: dict[str, list[str]] = {
    "Mexico": ["mexico", "mex"],
    "South Africa": ["south africa", "south african"],
    "Korea Republic": ["korea", "south korea", "korean"],
    "Czechia": ["czechia", "czech", "czech republic"],
    "Canada": ["canada", "canadian"],
    "Bosnia and Herzegovina": ["bosnia", "bosnia and herzegovina"],
    "United States": ["united states", "usa", "u s a", "us", "america", "u.s."],
    "Paraguay": ["paraguay", "par"],
    "Qatar": ["qatar"],
    "Switzerland": ["switzerland", "swiss"],
    "Brazil": ["brazil", "bra"],
    "Morocco": ["morocco"],
    "Haiti": ["haiti"],
    "Scotland": ["scotland", "scottish"],
    "Australia": ["australia", "aussie"],
    "Türkiye": ["turkiye", "turkey", "turkish"],
    "Germany": ["germany", "german"],
    "Curaçao": ["curacao", "curacau"],
    "Netherlands": ["netherlands", "dutch", "holland"],
    "Japan": ["japan", "japanese"],
    "Ivory Coast": ["ivory coast", "cote d'ivoire"],
    "Ecuador": ["ecuador"],
    "Sweden": ["sweden", "swedish"],
    "Tunisia": ["tunisia"],
    "Spain": ["spain", "spanish"],
    "Cape Verde": ["cape verde"],
    "Belgium": ["belgium", "belgian"],
    "Egypt": ["egypt", "egyptian"],
    "Saudi Arabia": ["saudi arabia", "saudi"],
    "Uruguay": ["uruguay"],
    "Iran": ["iran", "iranian"],
    "New Zealand": ["new zealand", "kiwi"],
    "France": ["france", "french"],
    "Senegal": ["senegal"],
    "Iraq": ["iraq", "iraqi"],
    "Norway": ["norway", "norwegian"],
    "Argentina": ["argentina", "argentine"],
    "Algeria": ["algeria"],
    "Austria": ["austria", "austrian"],
    "Jordan": ["jordan"],
    "Portugal": ["portugal", "portuguese"],
    "Congo DR": ["congo", "congo dr", "dr congo"],
    "Uzbekistan": ["uzbekistan"],
    "Colombia": ["colombia", "colombian"],
    "England": ["england", "english"],
    "Croatia": ["croatia", "croatian"],
    "Ghana": ["ghana"],
    "Panama": ["panama"],
}

TEAM_CODES: dict[str, list[str]] = {
    "Mexico": ["MEX"],
    "South Africa": ["RSA"],
    "Korea Republic": ["KOR"],
    "Czechia": ["CZE"],
    "Canada": ["CAN"],
    "Bosnia and Herzegovina": ["BIH"],
    "United States": ["USA"],
    "Paraguay": ["PAR"],
    "Qatar": ["QAT"],
    "Switzerland": ["SUI"],
    "Brazil": ["BRA"],
    "Morocco": ["MAR"],
    "Haiti": ["HAI"],
    "Scotland": ["SCO"],
    "Australia": ["AUS"],
    "Türkiye": ["TUR"],
    "Germany": ["GER"],
    "Curaçao": ["CUW"],
    "Netherlands": ["NED"],
    "Japan": ["JPN"],
    "Ivory Coast": ["CIV"],
    "Ecuador": ["ECU"],
    "Sweden": ["SWE"],
    "Tunisia": ["TUN"],
    "Spain": ["ESP"],
    "Cape Verde": ["CPV"],
    "Belgium": ["BEL"],
    "Egypt": ["EGY"],
    "Saudi Arabia": ["KSA"],
    "Uruguay": ["URU"],
    "Iran": ["IRN"],
    "New Zealand": ["NZL"],
    "France": ["FRA"],
    "Senegal": ["SEN"],
    "Iraq": ["IRQ"],
    "Norway": ["NOR"],
    "Argentina": ["ARG"],
    "Algeria": ["ALG"],
    "Austria": ["AUT"],
    "Jordan": ["JOR"],
    "Portugal": ["POR"],
    "Congo DR": ["COD"],
    "Uzbekistan": ["UZB"],
    "Colombia": ["COL"],
    "England": ["ENG"],
    "Croatia": ["CRO"],
    "Ghana": ["GHA"],
    "Panama": ["PAN"],
}

WATCH_HINTS = ("watch", "show", "play", "open", "game", "match", "find")


def search_terms_for_team(team_name: str) -> list[str]:
    terms = [team_name]
    terms.extend(TEAMS.get(team_name, []))
    terms.extend(TEAM_CODES.get(team_name, []))
    deduped: list[str] = []
    for term in terms:
        cleaned = term.strip()
        if cleaned and cleaned.lower() not in {t.lower() for t in deduped}:
            deduped.append(cleaned)
    return deduped


def parse_team_watch_command(text: str, threshold: int = 78) -> str | None:
    heard = re.sub(r"\s+", " ", text.strip().lower())
    if not heard:
        return None

    has_watch_intent = any(hint in heard for hint in WATCH_HINTS)
    best_team = None
    best_score = 0.0

    for team, aliases in TEAMS.items():
        candidates = [team.lower(), *[alias.lower() for alias in aliases]]
        candidates.extend(code.lower() for code in TEAM_CODES.get(team, []))
        for candidate in candidates:
            if len(candidate) < 3 and candidate not in {c.lower() for c in TEAM_CODES.get(team, [])}:
                continue
            if candidate in heard:
                score = 100.0
            else:
                score = max(fuzz.partial_ratio(heard, candidate), fuzz.token_set_ratio(heard, candidate))
            if score > best_score:
                best_score = score
                best_team = team

    if best_team is None or best_score < threshold:
        return None

    if has_watch_intent or "game" in heard or "match" in heard:
        return best_team

    # Allow a bare country name when the match is very strong (e.g. "argentina").
    if best_score >= 92:
        return best_team

    return None
