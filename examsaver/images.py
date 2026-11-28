from __future__ import annotations

import asyncio
import hashlib
import html
import io
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

import httpx
from PIL import Image, ImageChops

from .config import ASSETS_DIR, ensure_dirs
from .db import find_asset_by_sha, find_asset_by_source_url, insert_asset
from .safety import image_query_allowed

logger = logging.getLogger("examsaver.images")

USER_AGENT = "Examsaver/0.1 (local educational app)"
MAX_IMAGE_BYTES = 6 * 1024 * 1024
MAX_IMAGE_SIDE = 1600
MIN_IMAGE_WIDTH = 180
MIN_IMAGE_HEIGHT = 120
PROVIDER_TIMEOUT = 5.0
DOWNLOAD_TIMEOUT = 20.0
PROVIDER_COOLDOWN = 300.0

CHEMISTRY_ALIASES: dict[str, str] = {
    "乙醇": "ethanol",
    "酒精": "ethanol",
    "苯": "benzene",
    "水": "water",
    "甲烷": "methane",
    "乙酸": "acetic acid",
    "醋酸": "acetic acid",
    "葡萄糖": "glucose",
    "果糖": "fructose",
    "蔗糖": "sucrose",
    "咖啡因": "caffeine",
    "阿司匹林": "aspirin",
    "丙酮": "acetone",
    "甲醛": "formaldehyde",
    "乙烯": "ethylene",
    "乙炔": "acetylene",
    "氨": "ammonia",
    "二氧化碳": "carbon dioxide",
    "一氧化碳": "carbon monoxide",
    "硫酸": "sulfuric acid",
    "盐酸": "hydrochloric acid",
    "硝酸": "nitric acid",
    "氢氧化钠": "sodium hydroxide",
    "氯化钠": "sodium chloride",
    "碳酸钙": "calcium carbonate",
    "尿素": "urea",
    "甘油": "glycerol",
    "柠檬酸": "citric acid",
    "维生素C": "ascorbic acid",
    "青霉素": "penicillin",
    "丙酮酸": "pyruvic acid",
    "乳酸": "lactic acid",
    "胆固醇": "cholesterol",
    "肾上腺素": "epinephrine",
    "多巴胺": "dopamine",
    "血清素": "serotonin",
}

EN_TO_CN: dict[str, str] = {}
for _chinese, _english in CHEMISTRY_ALIASES.items():
    EN_TO_CN.setdefault(_english, _chinese)

CHEM_CONTEXT_TERMS = (
    "结构",
    "分子",
    "化学",
    "式",
    "模型",
    "compound",
    "molecule",
    "structure",
    "formula",
)

AMBIGUOUS_CHEM_NAMES = {
    "water",
    "ammonia",
    "oxygen",
    "nitrogen",
    "carbon dioxide",
    "carbon monoxide",
    "hydrogen",
}

PROVIDER_FAILURES: dict[str, float] = {}

PROVIDER_PRIORITY = {
    "PubChem": 0,
    "NCI CACTUS": 1,
    "Wikimedia Commons": 2,
    "Openverse": 3,
    "Pexels": 4,
    "Unsplash": 5,
    "Pixabay": 6,
}


@dataclass
class ImageCandidate:
    provider: str
    title: str
    image_url: str
    source_page: str
    license: str
    attribution: str
    query: str
    caption: str = ""
    thumbnail_url: str | None = None
    width: int | None = None
    height: int | None = None
    mime: str | None = None


def _clean_text(value: Any, limit: int = 240) -> str:
    text = html.unescape(str(value or ""))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def _license_is_clear(value: str) -> bool:
    norm = (value or "").lower().replace("_", "-")
    if not norm:
        return False
    if any(
        marker in norm
        for marker in ("noncommercial", "non-commercial", "-nc", " nc", "-nd", " nd", "no derivative")
    ):
        return False
    return any(
        marker in norm
        for marker in ("cc0", "public domain", "pdm", "cc by", "cc-by", "by-sa", "gfdl")
    )


def _dedupe_key(candidate: ImageCandidate) -> str:
    # Keep query parameters: PubChem's 2D and 3D images share a path and only
    # differ by record_type.
    return (candidate.image_url or "").split("#")[0].lower()


def _trim_structure_image(image: Image.Image) -> Image.Image:
    """Crop the generous white margins around PubChem structure drawings."""
    rgb = image.convert("RGB")
    width, height = rgb.size
    corners = [
        rgb.getpixel((0, 0)),
        rgb.getpixel((width - 1, 0)),
        rgb.getpixel((0, height - 1)),
        rgb.getpixel((width - 1, height - 1)),
    ]
    background = tuple(
        sorted(pixel[channel] for pixel in corners)[len(corners) // 2]
        for channel in range(3)
    )
    difference = ImageChops.difference(rgb, Image.new("RGB", rgb.size, background))
    mask = difference.convert("L").point(lambda value: 255 if value > 18 else 0)
    box = mask.getbbox()
    if not box:
        return image
    left, top, right, bottom = box
    pad = int(max(right - left, bottom - top) * 0.08) + 6
    left = max(0, left - pad)
    top = max(0, top - pad)
    right = min(width, right + pad)
    bottom = min(height, bottom + pad)
    if right - left < 60 or bottom - top < 30:
        return image
    return image.crop((left, top, right, bottom))


def chemistry_display_name(query: str) -> str:
    cleaned = (query or "").strip()
    return EN_TO_CN.get(cleaned.lower(), cleaned)


def detect_chemistry_entities(text: str) -> list[str]:
    found: list[str] = []
    lower = (text or "").lower()
    has_context = any(term in lower for term in CHEM_CONTEXT_TERMS)
    for chinese, english in CHEMISTRY_ALIASES.items():
        matched = chinese in text or re.search(rf"\b{re.escape(english)}\b", lower)
        if not matched:
            continue
        if not has_context and english in AMBIGUOUS_CHEM_NAMES:
            continue
        if english not in found:
            found.append(english)
    return found[:4]


def normalize_entities(entities: list[str], text: str) -> list[str]:
    result: list[str] = []
    for entity in list(entities or []) + detect_chemistry_entities(text):
        entity = (entity or "").strip()
        if not entity:
            continue
        entity = CHEMISTRY_ALIASES.get(entity, entity)
        if entity.lower() not in {item.lower() for item in result}:
            result.append(entity)
    return result[:4]


class Provider:
    name = "Provider"

    def enabled(self, settings: dict[str, Any]) -> bool:
        return True

    async def search(
        self,
        query: str,
        limit: int,
        settings: dict[str, Any],
        client: httpx.AsyncClient,
    ) -> list[ImageCandidate]:
        raise NotImplementedError


class PubChemProvider(Provider):
    name = "PubChem"

    async def search(self, query, limit, settings, client):
        query = (query or "").strip()
        if not query:
            return []
        encoded = quote(query, safe="")
        url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{encoded}/cids/JSON"
        try:
            response = await client.get(url)
            response.raise_for_status()
            payload = response.json()
            cids = (payload.get("IdentifierList") or {}).get("CID") or []
        except Exception as exc:
            logger.info("PubChem lookup failed for %s: %s", query, exc)
            return []
        candidates: list[ImageCandidate] = []
        display = chemistry_display_name(query)
        for cid in cids[: max(1, limit)]:
            source_page = f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}"
            two_d = (
                "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/"
                f"{cid}/PNG?record_type=2d&image_size=600x600"
            )
            three_d = (
                "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/"
                f"{cid}/PNG?record_type=3d"
            )
            candidates.append(
                ImageCandidate(
                    provider=self.name,
                    title=f"{display}（{query}，CID {cid}）",
                    image_url=two_d,
                    source_page=source_page,
                    license="PubChem / public domain",
                    attribution="PubChem, National Library of Medicine",
                    query=query,
                    caption=f"{display} 的二维结构式",
                    mime="image/png",
                )
            )
            candidates.append(
                ImageCandidate(
                    provider=self.name,
                    title=f"{display} 3D 构象（CID {cid}）",
                    image_url=three_d,
                    source_page=source_page,
                    license="PubChem / public domain",
                    attribution="PubChem, National Library of Medicine",
                    query=query,
                    caption=f"{display} 的 3D 构象",
                    mime="image/png",
                )
            )
        return candidates


class CactusProvider(Provider):
    name = "NCI CACTUS"

    async def search(self, query, limit, settings, client):
        query = (query or "").strip()
        if not query:
            return []
        display = chemistry_display_name(query)
        encoded = quote(query, safe="")
        return [
            ImageCandidate(
                provider=self.name,
                title=f"{display}（{query}，NCI）",
                image_url=f"https://cactus.nci.nih.gov/chemical/structure/{encoded}/image?format=png",
                source_page=f"https://cactus.nci.nih.gov/chemical/structure/{encoded}",
                license="NCI CACTUS / public domain",
                attribution="NCI CACTUS Chemical Structure Lookup Service",
                query=query,
                caption=f"{display} 的二维结构式（NCI）",
                mime="image/png",
            )
        ]


class WikimediaProvider(Provider):
    name = "Wikimedia Commons"

    def enabled(self, settings):
        return bool(settings.get("wikimedia_enabled", True))

    async def search(self, query, limit, settings, client):
        params = {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": f"filetype:bitmap {query}",
            "gsrnamespace": "6",
            "gsrlimit": str(max(1, limit)),
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|size",
            "iiurlwidth": "900",
        }
        try:
            response = await client.get("https://commons.wikimedia.org/w/api.php", params=params)
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            logger.info("Wikimedia search failed for %s: %s", query, exc)
            return []
        pages = (payload.get("query") or {}).get("pages") or {}
        results: list[ImageCandidate] = []
        for page in pages.values():
            info = (page.get("imageinfo") or [{}])[0]
            metadata = info.get("extmetadata") or {}
            license_name = _clean_text(
                (metadata.get("LicenseShortName") or {}).get("value", ""), 80
            )
            if not _license_is_clear(license_name):
                continue
            image_url = info.get("thumburl") or info.get("url")
            if not image_url:
                continue
            title = _clean_text(page.get("title", "").removeprefix("File:"), 160)
            artist = _clean_text((metadata.get("Artist") or {}).get("value", ""), 160)
            description = _clean_text(
                (metadata.get("ImageDescription") or {}).get("value", ""), 220
            )
            page_title = str(page.get("title", ""))
            results.append(
                ImageCandidate(
                    provider=self.name,
                    title=title or query,
                    image_url=image_url,
                    thumbnail_url=info.get("thumburl"),
                    source_page="https://commons.wikimedia.org/wiki/"
                    + quote(page_title.replace(" ", "_")),
                    license=license_name,
                    attribution=artist or "Wikimedia Commons",
                    query=query,
                    caption=description or title or query,
                    width=info.get("thumbwidth") or info.get("width"),
                    height=info.get("thumbheight") or info.get("height"),
                    mime=info.get("mime"),
                )
            )
        return results


class OpenverseProvider(Provider):
    name = "Openverse"

    def enabled(self, settings):
        return bool(settings.get("openverse_enabled", True))

    async def search(self, query, limit, settings, client):
        params = {
            "q": query,
            "page_size": str(max(1, min(limit, 20))),
            "license_type": "cc0,pdm,by,by-sa",
            "mature": "false",
        }
        try:
            response = await client.get("https://api.openverse.org/v1/images/", params=params)
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            logger.info("Openverse search failed for %s: %s", query, exc)
            return []
        results: list[ImageCandidate] = []
        for item in payload.get("results") or []:
            if item.get("mature"):
                continue
            license_code = str(item.get("license") or "").lower()
            if license_code not in {"cc0", "pdm", "by", "by-sa"}:
                continue
            version = str(item.get("license_version") or "").strip()
            if license_code == "cc0":
                license_name = f"CC0 {version}".strip()
            elif license_code == "pdm":
                license_name = "Public Domain Mark"
            else:
                license_name = f"CC {license_code.upper()} {version}".strip()
            image_url = item.get("url") or item.get("thumbnail")
            if not image_url:
                continue
            results.append(
                ImageCandidate(
                    provider=self.name,
                    title=_clean_text(item.get("title") or query, 160),
                    image_url=image_url,
                    thumbnail_url=item.get("thumbnail"),
                    source_page=item.get("foreign_landing_url") or item.get("detail_url") or "",
                    license=license_name,
                    attribution=_clean_text(item.get("creator") or "Openverse contributor", 160),
                    query=query,
                    caption=_clean_text(item.get("title") or query, 220),
                    width=item.get("width"),
                    height=item.get("height"),
                )
            )
        return results


class PexelsProvider(Provider):
    name = "Pexels"

    def enabled(self, settings):
        return bool((settings.get("pexels_api_key") or "").strip())

    async def search(self, query, limit, settings, client):
        key = (settings.get("pexels_api_key") or "").strip()
        if not key:
            return []
        try:
            response = await client.get(
                "https://api.pexels.com/v1/search",
                params={"query": query, "per_page": max(1, min(limit, 10)), "orientation": "landscape"},
                headers={"Authorization": key},
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            logger.info("Pexels search failed for %s: %s", query, exc)
            return []
        results: list[ImageCandidate] = []
        for photo in payload.get("photos") or []:
            src = photo.get("src") or {}
            image_url = src.get("large") or src.get("medium")
            if not image_url:
                continue
            results.append(
                ImageCandidate(
                    provider=self.name,
                    title=_clean_text(photo.get("alt") or query, 160),
                    image_url=image_url,
                    thumbnail_url=src.get("medium"),
                    source_page=photo.get("url") or "",
                    license="Pexels License",
                    attribution=f"Photo by {_clean_text(photo.get('photographer') or 'Pexels contributor', 80)} on Pexels",
                    query=query,
                    caption=_clean_text(photo.get("alt") or query, 220),
                    width=photo.get("width"),
                    height=photo.get("height"),
                )
            )
        return results


class UnsplashProvider(Provider):
    name = "Unsplash"

    def enabled(self, settings):
        return bool((settings.get("unsplash_access_key") or "").strip())

    async def search(self, query, limit, settings, client):
        key = (settings.get("unsplash_access_key") or "").strip()
        if not key:
            return []
        try:
            response = await client.get(
                "https://api.unsplash.com/search/photos",
                params={
                    "query": query,
                    "per_page": max(1, min(limit, 10)),
                    "content_filter": "high",
                },
                headers={"Authorization": f"Client-ID {key}"},
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            logger.info("Unsplash search failed for %s: %s", query, exc)
            return []
        results: list[ImageCandidate] = []
        for photo in payload.get("results") or []:
            urls = photo.get("urls") or {}
            image_url = urls.get("regular") or urls.get("small")
            if not image_url:
                continue
            user = photo.get("user") or {}
            results.append(
                ImageCandidate(
                    provider=self.name,
                    title=_clean_text(photo.get("alt_description") or query, 160),
                    image_url=image_url,
                    thumbnail_url=urls.get("small"),
                    source_page=(photo.get("links") or {}).get("html") or "",
                    license="Unsplash License",
                    attribution=f"Photo by {_clean_text(user.get('name') or 'Unsplash contributor', 80)} on Unsplash",
                    query=query,
                    caption=_clean_text(photo.get("alt_description") or query, 220),
                    width=photo.get("width"),
                    height=photo.get("height"),
                )
            )
        return results


class PixabayProvider(Provider):
    name = "Pixabay"

    def enabled(self, settings):
        return bool((settings.get("pixabay_api_key") or "").strip())

    async def search(self, query, limit, settings, client):
        key = (settings.get("pixabay_api_key") or "").strip()
        if not key:
            return []
        try:
            response = await client.get(
                "https://pixabay.com/api/",
                params={
                    "key": key,
                    "q": query,
                    "image_type": "photo",
                    "safesearch": "true",
                    "per_page": max(3, min(limit, 10)),
                },
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            logger.info("Pixabay search failed for %s: %s", query, exc)
            return []
        results: list[ImageCandidate] = []
        for hit in payload.get("hits") or []:
            image_url = hit.get("largeImageURL") or hit.get("webformatURL")
            if not image_url:
                continue
            results.append(
                ImageCandidate(
                    provider=self.name,
                    title=_clean_text(hit.get("tags") or query, 160),
                    image_url=image_url,
                    thumbnail_url=hit.get("webformatURL"),
                    source_page=hit.get("pageURL") or "",
                    license="Pixabay Content License",
                    attribution=f"Image by {_clean_text(hit.get('user') or 'Pixabay contributor', 80)} on Pixabay",
                    query=query,
                    caption=_clean_text(hit.get("tags") or query, 220),
                    width=hit.get("imageWidth"),
                    height=hit.get("imageHeight"),
                )
            )
        return results


GENERAL_PROVIDERS: list[Provider] = [
    WikimediaProvider(),
    OpenverseProvider(),
    PexelsProvider(),
    UnsplashProvider(),
    PixabayProvider(),
]
PUBCHEM_PROVIDER = PubChemProvider()
CACTUS_PROVIDER = CactusProvider()


class ImageService:
    def __init__(self, settings: dict[str, Any], count: int | None = None):
        self.settings = settings
        self.count = max(1, min(int(count or settings.get("image_count") or 4), 6))

    def _client(self) -> httpx.AsyncClient:
        timeout = httpx.Timeout(connect=4, read=PROVIDER_TIMEOUT, write=6, pool=6)
        return httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        )

    async def search(
        self,
        queries: list[str],
        chemistry_entities: list[str],
        text: str = "",
    ) -> list[dict[str, Any]]:
        ensure_dirs()
        queries = [q.strip() for q in (queries or []) if q.strip()][:2]
        entities = normalize_entities(chemistry_entities, text)
        if not queries and not entities:
            return []

        now = time.time()
        async with self._client() as client:
            assets: list[dict[str, Any]] = []
            seen: set[str] = set()
            attempted: set[str] = set()
            per_provider: dict[str, int] = {}

            async def collect(
                candidates: list[ImageCandidate], respect_caps: bool
            ) -> None:
                batch: list[ImageCandidate] = []
                batch_keys: list[str] = []
                provisional: dict[str, int] = {}
                batch_limit = max(6, self.count * 2)
                for candidate in candidates:
                    if len(assets) + len(batch) >= self.count:
                        break
                    key = _dedupe_key(candidate)
                    if not key or key in seen or key in attempted:
                        continue
                    if respect_caps:
                        max_per_provider = (
                            4
                            if candidate.provider in {"PubChem", "NCI CACTUS"}
                            else 2
                        )
                        if (
                            per_provider.get(candidate.provider, 0)
                            + provisional.get(candidate.provider, 0)
                            >= max_per_provider
                        ):
                            continue
                    attempted.add(key)
                    batch.append(candidate)
                    batch_keys.append(key)
                    provisional[candidate.provider] = (
                        provisional.get(candidate.provider, 0) + 1
                    )
                    if len(batch) >= batch_limit:
                        break
                if not batch:
                    return
                results = await asyncio.gather(
                    *(self._download(candidate, client) for candidate in batch),
                    return_exceptions=True,
                )
                for candidate, key, asset in zip(batch, batch_keys, results):
                    if len(assets) >= self.count:
                        return
                    if isinstance(asset, Exception) or not asset:
                        continue
                    if any(item["id"] == asset["id"] for item in assets):
                        seen.add(key)
                        continue
                    if respect_caps:
                        max_per_provider = (
                            4
                            if candidate.provider in {"PubChem", "NCI CACTUS"}
                            else 2
                        )
                        if per_provider.get(candidate.provider, 0) >= max_per_provider:
                            continue
                    seen.add(key)
                    per_provider[candidate.provider] = (
                        per_provider.get(candidate.provider, 0) + 1
                    )
                    assets.append(asset)

            chemistry_candidates: list[ImageCandidate] = []
            chemistry_tasks: list[asyncio.Task] = []
            for entity in entities[:3]:
                if self._provider_available(PUBCHEM_PROVIDER.name, now):
                    chemistry_tasks.append(
                        asyncio.create_task(
                            self._safe_search(PUBCHEM_PROVIDER, entity, 1, client)
                        )
                    )
                if self._provider_available(CACTUS_PROVIDER.name, now):
                    chemistry_tasks.append(
                        asyncio.create_task(
                            self._safe_search(CACTUS_PROVIDER, entity, 1, client)
                        )
                    )
            if chemistry_tasks:
                for results in await asyncio.gather(*chemistry_tasks):
                    chemistry_candidates.extend(results)
                await collect(self._rank(chemistry_candidates, queries), True)

            general_candidates: list[ImageCandidate] = []
            # For chemistry, 2D/3D/structure variants are more useful than
            # random photos. Only fall through to general providers when the
            # chemistry sources cannot provide at least three images.
            if len(assets) < min(3, self.count):
                general_tasks: list[asyncio.Task] = []
                for query in queries:
                    if not image_query_allowed(query):
                        continue
                    for provider in GENERAL_PROVIDERS:
                        if not provider.enabled(self.settings):
                            continue
                        if not self._provider_available(provider.name, now):
                            continue
                        general_tasks.append(
                            asyncio.create_task(
                                self._safe_search(provider, query, 3, client)
                            )
                        )
                if general_tasks:
                    for results in await asyncio.gather(*general_tasks):
                        general_candidates.extend(results)
                    await collect(self._rank(general_candidates, queries), True)

            if len(assets) < self.count:
                await collect(
                    self._rank(chemistry_candidates + general_candidates, queries),
                    False,
                )
            return assets

    @staticmethod
    def _provider_available(name: str, now: float) -> bool:
        return now - PROVIDER_FAILURES.get(name, 0.0) >= PROVIDER_COOLDOWN

    async def _safe_search(
        self,
        provider: Provider,
        query: str,
        limit: int,
        client: httpx.AsyncClient,
    ) -> list[ImageCandidate]:
        started = time.monotonic()
        try:
            results = await asyncio.wait_for(
                provider.search(query, limit, self.settings, client),
                timeout=PROVIDER_TIMEOUT,
            )
            elapsed = time.monotonic() - started
            if not results and elapsed > 3.0:
                # A slow empty response is usually a blocked/unreachable provider.
                PROVIDER_FAILURES[provider.name] = time.time()
                logger.info(
                    "%s returned no results after %.1fs; cooling down", provider.name, elapsed
                )
            else:
                PROVIDER_FAILURES.pop(provider.name, None)
            return results
        except Exception as exc:
            PROVIDER_FAILURES[provider.name] = time.time()
            logger.info("%s search failed for %s: %s", provider.name, query, exc)
            return []

    def _rank(
        self, candidates: list[ImageCandidate], queries: list[str]
    ) -> list[ImageCandidate]:
        tokens: set[str] = set()
        for query in queries:
            for token in re.split(r"[^\w一-鿿]+", query.lower()):
                if len(token) >= 2:
                    tokens.add(token)

        def score(candidate: ImageCandidate) -> tuple[int, int, int]:
            haystack = f"{candidate.title} {candidate.caption} {candidate.query}".lower()
            overlap = sum(1 for token in tokens if token in haystack)
            chemistry_boost = (
                0 if candidate.provider in {"PubChem", "NCI CACTUS"} else 1
            )
            return (chemistry_boost, -overlap, PROVIDER_PRIORITY.get(candidate.provider, 9))

        unique: dict[str, ImageCandidate] = {}
        for candidate in candidates:
            key = _dedupe_key(candidate)
            if key and key not in unique:
                unique[key] = candidate
        return sorted(unique.values(), key=score)

    async def _download(
        self, candidate: ImageCandidate, client: httpx.AsyncClient
    ) -> dict[str, Any] | None:
        url = candidate.image_url
        if not url or urlparse(url).scheme not in {"http", "https"}:
            return None
        cached = find_asset_by_source_url(url)
        if cached:
            return cached
        try:
            async with client.stream("GET", url, timeout=DOWNLOAD_TIMEOUT) as response:
                if response.status_code >= 400:
                    return None
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > MAX_IMAGE_BYTES:
                        return None
                    chunks.append(chunk)
            data = b"".join(chunks)
        except Exception as exc:
            logger.info("Image download failed for %s: %s", url, exc)
            return None

        try:
            with Image.open(io.BytesIO(data)) as image:
                image.load()
                if image.width < MIN_IMAGE_WIDTH or image.height < MIN_IMAGE_HEIGHT:
                    return None
                if image.width * image.height > 30_000_000:
                    return None
                force_png = candidate.provider in {"PubChem", "NCI CACTUS"}
                if force_png:
                    image = _trim_structure_image(image)
                if image.mode not in {"RGB", "RGBA"}:
                    image = image.convert("RGB")
                if max(image.size) > MAX_IMAGE_SIDE:
                    image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE), Image.Resampling.LANCZOS)
                output = io.BytesIO()
                if image.mode == "RGBA" or force_png:
                    image.save(output, format="PNG", optimize=True)
                    mime, extension = "image/png", "png"
                else:
                    image.save(output, format="JPEG", quality=88, optimize=True)
                    mime, extension = "image/jpeg", "jpg"
                width, height = image.size
            data = output.getvalue()
        except Exception as exc:
            logger.info("Image validation failed for %s: %s", url, exc)
            return None

        sha256 = hashlib.sha256(data).hexdigest()
        existing = find_asset_by_sha(sha256)
        if existing:
            return existing

        filename = f"{sha256}.{extension}"
        path = ASSETS_DIR / filename
        path.write_bytes(data)

        caption = _clean_text(candidate.caption or candidate.title or candidate.query, 220)
        title = _clean_text(candidate.title or candidate.query, 160)
        attribution = _clean_text(candidate.attribution or candidate.provider, 220)
        asset = insert_asset(
            {
                "provider": candidate.provider,
                "title": title,
                "caption": caption,
                "source_url": url,
                "source_page": candidate.source_page,
                "license": _clean_text(candidate.license, 100),
                "attribution": attribution,
                "local_path": filename,
                "mime": mime,
                "width": width,
                "height": height,
                "sha256": sha256,
                "query": candidate.query,
            }
        )
        return asset


def public_asset(asset: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": asset["id"],
        "provider": asset.get("provider", ""),
        "title": asset.get("title", ""),
        "caption": asset.get("caption", ""),
        "source_page": asset.get("source_page", ""),
        "license": asset.get("license", ""),
        "attribution": asset.get("attribution", ""),
        "mime": asset.get("mime", ""),
        "width": asset.get("width"),
        "height": asset.get("height"),
        "url": f"/api/assets/{asset['id']}",
    }
