"""Bounded, private JibalZone evidence collection; never publishes or sets sale prices."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import tempfile
import subprocess
from itertools import zip_longest
import time
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, parse_qs, urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

AGENT = "SmartTechnologyProductResearch/1.0"


def checked_url(url):
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.hostname not in {"www.jibalzone.com", "ecity-iq.com", "media.otek.io"}
        or parts.port not in (None, 443)
        or parts.username
        or parts.password
    ):
        raise ValueError("Only approved public supplier HTTPS sources are supported")
    return urldefrag(url)[0]


class PublicRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        return super().redirect_request(
            request, fp, code, message, headers, checked_url(newurl)
        )


def read_response(response, clock=time.monotonic):
    deadline = clock() + 25
    chunks, size = [], 0
    while True:
        if clock() >= deadline:
            raise TimeoutError("Supplier response exceeded the 25-second read budget")
        chunk = response.read1(64 * 1024)
        if not chunk:
            return b"".join(chunks)
        size += len(chunk)
        if size > 20 * 1024 * 1024:
            raise ValueError("Source response exceeds 20 MiB")
        chunks.append(chunk)


def read_url(url):
    checked_url(url)
    time.sleep(0.75)
    if urlsplit(url).hostname in {'ecity-iq.com', 'media.otek.io'}:
        result = subprocess.run(['curl', '--fail', '--silent', '--show-error', '--max-time', '25',
            '--max-filesize', str(20 * 1024 * 1024), '--proto', '=https', '--globoff', '--dump-header', '-', quote(url, safe=':/?&=%+@')],
            capture_output=True, timeout=30)
        if result.returncode: raise OSError('Supplier HTTP request failed: ' + result.stderr.decode()[-300:])
        header, body = result.stdout.split(b'\r\n\r\n', 1)
        if header.startswith(b'HTTP/1.1 200 Connection established'):
            header, body = body.split(b'\r\n\r\n', 1)
        status = int(header.splitlines()[0].split()[1])
        if status != 200 or len(body) > 20 * 1024 * 1024: raise ValueError('Supplier response must be bounded HTTP 200')
        mime = next((h.split(b':',1)[1].decode().strip().split(';')[0] for h in header.splitlines() if h.lower().startswith(b'content-type:')), '')
        return body, mime
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.build_opener(PublicRedirect()).open(request, timeout=10) as response:
        return read_response(response), response.headers.get_content_type()


def compact(text):
    return " ".join(text.split())


class ProductHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta, self.links, self.stack = {}, [], []
        self.title, self.sku, self.display_prices, self.specifications = "", "", [], []
        self.gallery, self.variant_photos, self.variant_skus = [], {}, {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta":
            self.meta.setdefault(
                attrs.get("property", attrs.get("itemprop", "")),
                attrs.get("content", ""),
            )
        if tag == "a" and attrs.get("href"):
            self.links.append(attrs["href"])
        if tag == 'img' and any('jibal-product-gallery__image' in node['attrs'].get('class','').split() for node in self.stack):
            self.gallery.append(attrs.get('src',''))
        if tag == 'input' and attrs.get('data-enity-photo-id') and attrs.get('data-matrix-entity-id'):
            self.variant_photos[attrs['data-matrix-entity-id']] = attrs['data-enity-photo-id']
        if tag not in {
            "meta",
            "img",
            "input",
            "link",
            "br",
            "hr",
            "source",
            "area",
            "base",
            "embed",
            "param",
            "wbr",
        }:
            if len(self.stack) >= 128:
                raise ValueError("Product HTML is nested too deeply")
            self.stack.append({"tag": tag, "attrs": attrs, "text": [], "cells": []})

    def handle_data(self, text):
        if any(node["tag"] in {"script", "style"} for node in self.stack):
            return
        for node in self.stack:
            node["text"].append(text)

    def handle_endtag(self, tag):
        index = next(
            (
                i
                for i in range(len(self.stack) - 1, -1, -1)
                if self.stack[i]["tag"] == tag
            ),
            None,
        )
        if index is None:
            return
        node = self.stack[index]
        self.stack = self.stack[:index]
        text, attrs = compact("".join(node["text"])), node["attrs"]
        classes = attrs.get("class", "").split()
        if tag == "h1" and "product_title" in classes and not self.title:
            self.title = text
        if "sku" in classes and attrs.get("data-entity-id") == "main":
            self.sku = text
        elif 'sku' in classes and attrs.get('data-entity-id'):
            self.variant_skus[attrs['data-entity-id']] = text
        if (
            tag == "span"
            and "amount" in classes
            and not any(p["tag"] == "del" for p in self.stack)
            and any(
                p["tag"] == "p"
                and "price" in p["attrs"].get("class", "").split()
                and p["attrs"].get("data-entity-id") == "main"
                for p in self.stack
            )
        ):
            self.display_prices.append(text)
        if tag in {"th", "td"}:
            row = next((p for p in reversed(self.stack) if p["tag"] == "tr"), None)
            if row is not None:
                row["cells"].append(text)
        if tag == "tr" and len(node["cells"]) == 2 and all(node["cells"]):
            self.specifications.append(dict(zip(("label", "value"), node["cells"])))


def discover(html, collection):
    parser = ProductHTML()
    parser.feed(html)
    result = []
    for link in parser.links:
        try:
            url = checked_url(urljoin(collection, link))
        except ValueError:
            continue
        if (urlsplit(url).hostname == urlsplit(collection).hostname and
                urlsplit(url).path.startswith('/p/' if urlsplit(collection).hostname == 'ecity-iq.com' else '/ku/product/')
                and url not in result):
            result.append(url)
    return result


def amount(value):
    value = value.strip()
    if not re.fullmatch(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?", value):
        return None
    number = Decimal(value.replace(",", ""))
    return str(number) if number > 0 else None


def parse_product(html, url):
    checked_url(url)
    if urlsplit(url).hostname == 'ecity-iq.com':
        from ecity_products import parse_product as parse_ecity
        return parse_ecity(html, url)
    parser = ProductHTML()
    if len(html) > 2 * 1024 * 1024:
        raise ValueError("Product HTML exceeds 2 MiB")
    parser.feed(html)
    meta = parser.meta
    prices = []
    price, currency = (
        amount(meta.get("product:price:amount", "")),
        meta.get("product:price:currency"),
    )
    if price and currency in {"USD", "IQD"}:
        prices.append({"amount": price, "currency": currency, "evidence": "metadata"})
    for text in parser.display_prices:
        match = re.fullmatch(r"ع\.د\s*([0-9,.]+)", text)
        if match and (price := amount(match[1])):
            row = {"amount": price, "currency": "IQD", "evidence": "selected_display"}
            if row not in prices:
                prices.append(row)
    availability = meta.get("product:availability", "").strip()
    schema_stock = meta.get("availability", "")
    availability = (
        "out_of_stock"
        if availability == "بەردەست نیە" or schema_stock.endswith("/OutOfStock")
        else "in_stock"
        if availability == "بەردەستە" or schema_stock.endswith("/InStock")
        else "unknown"
    )
    gallery = []
    selected_photos = {parser.variant_photos[key] for key, sku in parser.variant_skus.items()
                       if sku == parser.sku and key in parser.variant_photos}
    canonical = re.search(r'/media/(\d+)/',meta.get('og:image',''))
    for candidate in parser.gallery:
        try:
            candidate = checked_url(candidate)
        except ValueError:
            continue
        match = re.fullmatch(r'/media/(\d+)/conversions/([^/]+)-slider\.(jpg|png|webp)',urlsplit(candidate).path)
        if not match:
            continue
        if selected_photos:
            if len(selected_photos) != 1 or match[1] not in selected_photos:
                continue
        elif parser.variant_photos and (not canonical or match[1] != canonical[1]):
            continue
        gallery.append((candidate,match))
    image_candidates = []
    if gallery:
        slider,match = gallery[0]
        image_candidates = [f'https://www.jibalzone.com/media/{match[1]}/{match[2]}.{match[3]}',slider]
    image = image_candidates[0] if image_candidates else None
    if not parser.gallery:
        image = meta.get('og:image')
    if image:
        try:
            image = checked_url(image)
            if not urlsplit(image).path.startswith("/media/"):
                image = None
        except ValueError:
            image = None
    holds = []
    for missing, reason in [
        (not parser.title, "missing_title"),
        (not parser.sku, "missing_selected_sku"),
        (not prices, "missing_price"),
        (not image, "missing_image"),
        (availability == "unknown", "unknown_availability"),
        (availability == "out_of_stock", "out_of_stock"),
        (len({p["currency"] for p in prices}) > 1, "multiple_source_currencies"),
    ]:
        if missing:
            holds.append(reason)
    return {
        "url": url,
        "title": parser.title,
        "sku": parser.sku,
        "supplier_product_id": meta.get("product:retailer_item_id"),
        "description": meta.get("og:description", "")[:4000],
        "specifications": parser.specifications[:40],
        "condition": meta.get("product:condition") or "unknown",
        "availability": availability,
        "prices": prices,
        "image_url": image,
        "image_candidates": image_candidates or ([image] if image else []),
        "holds": holds,
        "sellable": False,
    }


def select_source_price(observation, policy):
    preferred = policy.get("preferred_currency")
    if preferred not in {"IQD", "USD"}:
        return
    choices = [row for row in observation["prices"] if row["currency"] == preferred]
    if not choices and policy.get("allow_original_USD"):
        choices = [row for row in observation["prices"] if row["currency"] == "USD"]
    displayed = [row for row in choices if row["evidence"] == "selected_display"]
    choices = displayed or choices
    if len({row["amount"] for row in choices}) != 1:
        return
    observation["selected_source_price"] = choices[0]
    observation["holds"] = [
        reason
        for reason in observation["holds"]
        if reason != "multiple_source_currencies"
    ]
    observation["price_selection_method"] = "owner_currency_preference_no_conversion"


def atomic_json(path, value):
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, delete=False, encoding="utf-8"
    ) as temporary:
        json.dump(value, temporary, ensure_ascii=False, indent=2)
        temporary.write("\n")
        name = temporary.name
        temporary.flush()
        os.fsync(temporary.fileno())
    os.replace(name, path)


def collect(state, max_products, fetch=read_url, refresh_url=None, supplier=None, image_url=None):
    if image_url and not refresh_url:
        raise ValueError('An alternate image requires one exact product refresh URL')
    if not 1 <= max_products <= 20:
        raise ValueError("Choose an explicit batch of 1–20 products")
    state = Path(state)
    workflow = json.loads((state / "workflow.json").read_text())
    sources = workflow.get("supplier_sources", [])
    if supplier:
        from supplier_policy import supplier_id
        sources = [source for source in sources if supplier_id({'url': source['url']}) == supplier]
        if not sources: raise ValueError('Choose a configured supplier')
    if not sources:
        raise ValueError("No owner-approved supplier source is configured")
    with (state / "collector.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = state / "products.json"
        catalog = (
            json.loads(path.read_text())
            if path.exists()
            else {"schema_version": 1, "products": {}}
        )
        if catalog.get("schema_version") != 1 or not isinstance(
            catalog.get("products"), dict
        ):
            raise ValueError("Unsupported catalogue; existing data was preserved")
        policy = workflow.get("pricing") or {}
        for row in catalog["products"].values():
            select_source_price(row["source_observation"], policy)
        stamp = datetime.now(timezone.utc).isoformat()
        results, errors, added, attempted = [], [], 0, 0
        known = {r["source_observation"]["url"]: r["source_observation"] for r in catalog["products"].values()}
        cached = known.get(refresh_url, {})
        if refresh_url and cached.get("collection_url") in {s["url"] for s in sources}:
            sources = [s for s in sources if s["url"] == cached["collection_url"]]
        policies = {}
        def permitted(url):
            host = urlsplit(checked_url(url)).hostname
            if host not in policies:
                robots = RobotFileParser()
                robots.parse(fetch('https://' + host + '/robots.txt')[0].decode('utf-8').splitlines())
                policies[host] = robots
            return policies[host].can_fetch(AGENT, url)

        def page(url):
            if not permitted(url):
                raise ValueError("Supplier robots policy disallows this URL")
            return fetch(url)

        page_limit = workflow.get("collector", {}).get("max_collection_pages", 10)
        if type(page_limit) is not int or not 1 <= page_limit <= 50:
            raise ValueError("Choose a collection page budget of 1–50")
        candidates = {}
        for source in sources:
            collection = checked_url(source["url"])
            if not (urlsplit(collection).hostname == 'www.jibalzone.com' and urlsplit(collection).path.startswith('/ku/collection/')
                    or urlsplit(collection).hostname == 'ecity-iq.com' and urlsplit(collection).path.startswith('/c/')):
                raise ValueError("Use an approved collection URL")
            queued, visited = [collection], set()
            hint = cached.get("collection_page")
            if hint and cached.get("collection_url") == collection:
                hint = checked_url(hint)
                if urlsplit(hint).path == urlsplit(collection).path:
                    query = parse_qs(urlsplit(hint).query)
                    if not query or (set(query) == {"page"} and len(query["page"]) == 1
                            and query["page"][0].isascii() and query["page"][0].isdigit()
                            and 1 <= int(query["page"][0]) <= page_limit):
                        queued.insert(0, hint)
            while queued and len(visited) < page_limit:
                current = queued.pop(0)
                if current in visited:
                    continue
                visited.add(current)
                try:
                    raw, content_type = page(current)
                    if content_type != "text/html":
                        raise ValueError("Collection did not return HTML")
                    html = raw.decode("utf-8")
                except (OSError, ValueError) as error:
                    errors.append({"url": current, "error_type": type(error).__name__, "error": str(error)[:300]})
                    continue
                for link in discover(html, current):
                    candidates.setdefault(link, (collection, current))
                if refresh_url in candidates:
                    break
                parser = ProductHTML()
                parser.feed(html)
                for link in parser.links:
                    try:
                        candidate = checked_url(urljoin(current, link))
                    except ValueError:
                        continue
                    parts = urlsplit(candidate)
                    query = parse_qs(parts.query)
                    if (parts.path == urlsplit(collection).path and set(query) == {"page"}
                            and len(query["page"]) == 1 and query["page"][0].isascii()
                            and query["page"][0].isdigit() and 1 <= int(query["page"][0]) <= page_limit
                            and candidate not in visited and candidate not in queued):
                        queued.append(candidate)
            if refresh_url in candidates:
                break
        if not candidates and errors and all('robots policy disallows' in e['error'] for e in errors):
            raise ValueError('Supplier robots policy disallows all configured collections')
        ledger_file = state / "daily-ledger.json"
        intents = json.loads(ledger_file.read_text()).get("intents", []) if ledger_file.exists() else []
        used_ids = {r.get("product_id") for r in intents if r.get("format", "feed") == "feed" and r["status"] != "held"}
        used_urls = {r["source_observation"]["url"] for r in catalog["products"].values() if r.get("id") in used_ids}
        links = sorted(candidates, key=lambda url: (url in known, url in used_urls, known.get(url, {}).get("observed_at", "")))
        groups = {}
        for link in links:
            key = candidates[link][0] if supplier else urlsplit(link).hostname
            groups.setdefault(key, []).append(link)
        links = [link for batch in zip_longest(*groups.values()) for link in batch if link]
        if refresh_url:
            if checked_url(refresh_url) not in candidates:
                raise ValueError("Refresh product is absent from the approved collection")
            links = [refresh_url]
        for url in links[:max_products]:
            attempted += 1
            try:
                raw, content_type = page(url)
                if content_type != "text/html":
                    raise ValueError("Product did not return HTML")
                observation = parse_product(raw.decode("utf-8"), url) | {
                    "observed_at": datetime.now(timezone.utc).isoformat(),
                    "source_sha256": hashlib.sha256(raw).hexdigest(),
                    "collection_url": candidates[url][0],
                    "collection_page": candidates[url][1],
                }
                previous_image = known.get(url, {})
                if image_url and image_url not in observation['image_candidates']:
                    raise ValueError('Alternate image is absent from this verified product gallery')
                key = hashlib.sha256(
                    (observation.get("supplier_id", "jibalzone") + ":" + (observation["sku"] or url)).encode()
                ).hexdigest()[:24]
                from alternate_images import apply_saved
                external_image = not image_url and apply_saved(state, key, observation)
                image_path = Path(previous_image.get("local_image", ""))
                reusable = (previous_image.get("image_url") in observation['image_candidates']
                            and (not image_url or previous_image.get('image_url') == image_url)
                            and image_path.is_file() and image_path.resolve().is_relative_to((state / "source-images").resolve())
                            and 0 <= time.time() - image_path.stat().st_mtime <= 86400
                            and image_path.stat().st_size <= 20 * 1024 * 1024
                            and image_path.stem == hashlib.sha256(image_path.read_bytes()).hexdigest())
                if external_image:
                    pass
                elif reusable:
                    observation["local_image"] = str(image_path)
                    observation['image_url'] = previous_image['image_url']
                    observation["image_verification"] = "unchanged_source_url_and_verified_private_sha256_within_24h"
                elif observation["image_url"]:
                    preferred = previous_image.get('image_url')
                    choices = ([image_url] if image_url else
                               ([preferred] if preferred in observation['image_candidates'] else [])
                               + [candidate for candidate in observation['image_candidates'] if candidate != preferred])
                    for candidate_image in choices:
                        try:
                            data, mime = fetch(candidate_image) if urlsplit(candidate_image).hostname == 'media.otek.io' else page(candidate_image)
                            extensions = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
                            if mime not in extensions or not (
                                data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n"))
                                or data.startswith(b"RIFF") and data[8:12] == b"WEBP"
                            ):
                                raise ValueError("Source image is not a supported image file")
                            directory = state / "source-images"
                            directory.mkdir(exist_ok=True, mode=0o700)
                            image = directory / (hashlib.sha256(data).hexdigest() + extensions[mime])
                            if not image.exists() or hashlib.sha256(image.read_bytes()).hexdigest() != image.stem:
                                image.write_bytes(data)
                                image.chmod(0o600)
                            image.touch()
                            observation['image_url'] = candidate_image
                            observation["local_image"] = str(image)
                            break
                        except (OSError, ValueError) as error:
                            errors.append({"url": candidate_image, "error_type": type(error).__name__, "error": str(error)[:300]})
                    if not observation.get('local_image'):
                        observation["holds"].append("source_image_unavailable")
                select_source_price(observation, policy)
                previous = catalog["products"].get(key, {})
                added += not bool(previous)
                catalog["products"][key] = previous | {
                    "id": key,
                    "source_observation": observation,
                }
                atomic_json(path, catalog)
                results.append({"id": key, "source_observation": observation})
            except (OSError, ValueError) as error:
                errors.append(
                    {
                        "url": url,
                        "error_type": type(error).__name__,
                        "error": str(error)[:300],
                    }
                )
        directory = state / "observations"
        directory.mkdir(exist_ok=True, mode=0o700)
        atomic_json(
            directory / (stamp.replace(":", "-") + ".json"),
            {"products": results, "errors": errors},
        )
        atomic_json(path, catalog)
        return {
            "attempted_products": attempted,
            "observed_products": len(results),
            "new_products": added,
            "total_products": len(catalog["products"]),
            "held_products": sum(
                bool(r["source_observation"]["holds"]) for r in results
            ),
            "errors": errors,
            "published": False,
            "catalogue": str(path),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--state",
        type=Path,
        default=Path.home() / "Library/Application Support/SmartTechnology/Saman",
    )
    parser.add_argument("--max-products", type=int, required=True)
    parser.add_argument("--supplier", help="Collect only this configured supplier ID, preserving the shared catalogue and history")
    parser.add_argument("--refresh-url", help="Recheck one product from the approved collection before publication")
    parser.add_argument("--image-url", help="Use an alternative from that exact refreshed product gallery; never another product's photo")
    args = parser.parse_args()
    print(json.dumps(collect(args.state, args.max_products, refresh_url=args.refresh_url, supplier=args.supplier, image_url=args.image_url), ensure_ascii=False))
