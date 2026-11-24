#!/usr/bin/env python3
"""Provider-neutral link-in-bio profile validation and static-site rendering.

This core is deliberately offline and dependency-free. Network auditing and
publishing are separate adapters; URL checks must use external_services.py.
"""
from __future__ import annotations
import argparse, html, json, re, sys
from pathlib import Path
from urllib.parse import urlsplit

SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
IDENTIFIER = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")

def _valid_web_url(value: object) -> bool:
    if not isinstance(value, str) or not value or any(ord(c) < 32 for c in value):
        return False
    try:
        parsed = urlsplit(value)
        return parsed.scheme.lower() in {"https", "http"} and bool(parsed.hostname) and parsed.username is None and parsed.password is None and not any(c.isspace() for c in value)
    except ValueError:
        return False

def validate_profile(profile: object) -> list[str]:
    """Return all validation errors; an empty list means the profile is valid."""
    errors: list[str] = []
    if not isinstance(profile, dict):
        return ["profile must be a JSON object"]
    if profile.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    slug = profile.get("slug")
    if not isinstance(slug, str) or not SLUG.fullmatch(slug):
        errors.append("slug must be lowercase alphanumeric words separated by single hyphens")
    name = profile.get("name")
    if not isinstance(name, str) or not name.strip() or len(name) > 120:
        errors.append("name must be a non-empty string of at most 120 characters")
    bio = profile.get("bio", "")
    if not isinstance(bio, str) or len(bio) > 500:
        errors.append("bio must be a string of at most 500 characters")
    locale = profile.get("locale", "en")
    if not isinstance(locale, str) or not re.fullmatch(r"[a-z]{2,3}(?:-[A-Z]{2})?", locale):
        errors.append("locale must be a language tag such as en or en-CA")
    if profile.get("avatar_url") is not None and not _valid_web_url(profile["avatar_url"]):
        errors.append("avatar_url must be an absolute HTTP(S) URL without embedded credentials")
    theme = profile.get("theme", {})
    if not isinstance(theme, dict):
        errors.append("theme must be an object")
    else:
        for key in ("background", "foreground", "accent"):
            if key in theme and (not isinstance(theme[key], str) or not COLOR.fullmatch(theme[key])):
                errors.append(f"theme.{key} must be a six-digit hexadecimal color")
    links = profile.get("links")
    if not isinstance(links, list) or not links:
        errors.append("links must be a non-empty array")
        links = []
    seen_ids: set[str] = set()
    for index, link in enumerate(links):
        prefix = f"links[{index}]"
        if not isinstance(link, dict):
            errors.append(f"{prefix} must be an object")
            continue
        identifier = link.get("id")
        if not isinstance(identifier, str) or not IDENTIFIER.fullmatch(identifier):
            errors.append(f"{prefix}.id must be a 1-64 character identifier")
        elif identifier in seen_ids:
            errors.append(f"{prefix}.id must be unique")
        else:
            seen_ids.add(identifier)
        label = link.get("label")
        if not isinstance(label, str) or not label.strip() or len(label) > 100:
            errors.append(f"{prefix}.label must be a non-empty string of at most 100 characters")
        if not _valid_web_url(link.get("url")):
            errors.append(f"{prefix}.url must be an absolute HTTP(S) URL without embedded credentials")
        description = link.get("description", "")
        if not isinstance(description, str) or len(description) > 240:
            errors.append(f"{prefix}.description must be a string of at most 240 characters")
        position = link.get("position", index)
        if not isinstance(position, int) or isinstance(position, bool) or position < 0:
            errors.append(f"{prefix}.position must be a non-negative integer")
    analytics = profile.get("analytics", {"provider": "none"})
    if not isinstance(analytics, dict) or analytics.get("provider", "none") != "none":
        errors.append("analytics.provider must be none in the core renderer; analytics adapters are not enabled")
    return errors

def render_profile(profile: dict) -> tuple[str, str]:
    """Render an accessible static page and separate stylesheet."""
    errors = validate_profile(profile)
    if errors:
        raise ValueError("; ".join(errors))
    esc = lambda value: html.escape(str(value), quote=True)
    theme = profile.get("theme", {})
    background, foreground, accent = (theme.get("background", "#101827"), theme.get("foreground", "#f8fafc"), theme.get("accent", "#7dd3fc"))
    avatar = profile.get("avatar_url")
    avatar_html = f'<img class="avatar" src="{esc(avatar)}" alt="{esc(profile.get("avatar_alt") or (profile["name"] + " profile image"))}">' if avatar else ""
    links = sorted(profile["links"], key=lambda item: (item.get("position", 0), item["id"]))
    link_html = []
    for item in links:
        detail = f'<span class="description">{esc(item["description"])}</span>' if item.get("description") else ""
        link_html.append(f'<li><a class="link" href="{esc(item["url"])}" target="_blank" rel="noopener noreferrer"><span>{esc(item["label"])}</span>{detail}</a></li>')
    title, bio = esc(profile["name"]), esc(profile.get("bio", ""))
    document = f"""<!doctype html>
<html lang="{esc(profile.get('locale', 'en'))}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{bio}">
<meta name="referrer" content="strict-origin-when-cross-origin">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; img-src 'self' https:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'">
<title>{title}</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
<a class="skip-link" href="#links">Skip to links</a>
<main class="profile">
<header class="profile-header">{avatar_html}<h1>{title}</h1><p class="bio">{bio}</p></header>
<nav aria-label="Profile links"><h2 id="links">Links</h2><ul class="links">{''.join(link_html)}</ul></nav>
</main>
</body>
</html>
"""
    stylesheet = f""":root {{
  color-scheme: light dark;
  --background: {background};
  --foreground: {foreground};
  --accent: {accent};
  font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; min-height: 100vh; background: var(--background); color: var(--foreground); }}
.profile {{ width: min(100% - 2rem, 42rem); margin: 0 auto; padding: 3rem 0; }}
.profile-header {{ text-align: center; margin-bottom: 2rem; }}
.avatar {{ width: 7rem; height: 7rem; object-fit: cover; border-radius: 50%; }}
h1 {{ margin: 1rem 0 .5rem; font-size: clamp(1.8rem, 6vw, 2.5rem); }}
.bio {{ line-height: 1.6; }}
.links {{ list-style: none; padding: 0; display: grid; gap: .8rem; }}
.link {{ display: grid; gap: .25rem; padding: 1rem 1.2rem; border: 1px solid currentColor; border-radius: .8rem; color: var(--foreground); text-decoration: none; }}
.link:hover, .link:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
.description {{ font-size: .9rem; opacity: .8; }}
.skip-link {{ position: absolute; left: -9999px; }}
.skip-link:focus {{ left: 1rem; top: 1rem; z-index: 1; padding: .6rem; background: var(--background); color: var(--foreground); }}
@media (prefers-reduced-motion: reduce) {{ *, *::before, *::after {{ scroll-behavior: auto !important; transition: none !important; }} }}
"""
    return document, stylesheet

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate", help="validate a canonical profile JSON file")
    validate.add_argument("profile", type=Path)
    render = sub.add_parser("render", help="render a canonical profile to a static directory")
    render.add_argument("profile", type=Path)
    render.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        profile = json.loads(args.profile.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read profile JSON: {exc}", file=sys.stderr)
        return 2
    errors = validate_profile(profile)
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1
    if args.command == "validate":
        print(f"valid profile: {profile['slug']}")
        return 0
    try:
        page, stylesheet = render_profile(profile)
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "index.html").write_text(page, encoding="utf-8")
        (args.output / "style.css").write_text(stylesheet, encoding="utf-8")
    except OSError as exc:
        print(f"error: cannot write output: {exc}", file=sys.stderr)
        return 2
    print(f"rendered {profile['slug']} to {args.output}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
