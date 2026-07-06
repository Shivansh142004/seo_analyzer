"""
crawler.py
----------
Custom-built website crawler and SEO data extractor.
No paid third-party SEO APIs are used. Only `requests` (HTTP) and
`BeautifulSoup` (HTML parsing) — both free, open-source libraries.
"""
import re
import time
import socket
from urllib.parse import urlparse, urljoin

import requests
from bs4 import BeautifulSoup
from django.conf import settings

try:
    import textstat
except ImportError:  # pragma: no cover
    textstat = None

STOPWORDS = set("""
a about above after again against all am an and any are aren't as at be because
been before being below between both but by can't cannot could couldn't did
didn't do does doesn't doing don't down during each few for from further had
hadn't has hasn't have haven't having he he'd he'll he's her here here's hers
herself him himself his how how's i i'd i'll i'm i've if in into is isn't it
it's its itself let's me more most mustn't my myself no nor not of off on once
only or other ought our ours ourselves out over own same shan't she she'd
she'll she's should shouldn't so some such than that that's the their theirs
them themselves then there there's these they they'd they'll they're they've
this those through to too under until up very was wasn't we we'd we'll we're
we've were weren't what what's when when's where where's which while who
who's whom why why's with won't would wouldn't you you'd you'll you're you've
your yours yourself yourselves
""".split())


class CrawlError(Exception):
    pass


def _get_domain(url):
    return urlparse(url).netloc.lower().replace('www.', '')


def fetch_url(url, timeout=None):
    """Fetch a URL and return (response, elapsed_seconds, redirect_chain)."""
    timeout = timeout or getattr(settings, 'CRAWLER_TIMEOUT', 10)
    headers = {'User-Agent': getattr(settings, 'CRAWLER_USER_AGENT', 'SEOAnalyzerBot/1.0')}
    start = time.time()
    try:
        resp = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
    except requests.exceptions.RequestException as e:
        raise CrawlError(f"Failed to fetch {url}: {e}")
    elapsed = time.time() - start
    redirect_chain = [r.url for r in resp.history]
    return resp, elapsed, redirect_chain


def check_robots_txt(base_url):
    parsed = urlparse(base_url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        resp = requests.get(robots_url, timeout=6)
        exists = resp.status_code == 200
        content = resp.text if exists else ''
        disallows_all = bool(re.search(r'Disallow:\s*/\s*$', content, re.MULTILINE))
        sitemap_lines = re.findall(r'Sitemap:\s*(\S+)', content, re.IGNORECASE)
        return {
            'exists': exists,
            'url': robots_url,
            'disallows_all': disallows_all,
            'sitemaps_declared': sitemap_lines,
        }
    except requests.exceptions.RequestException:
        return {'exists': False, 'url': robots_url, 'disallows_all': False, 'sitemaps_declared': []}


def check_sitemap(base_url, declared_sitemaps=None):
    parsed = urlparse(base_url)
    candidates = declared_sitemaps or []
    default_sitemap = f"{parsed.scheme}://{parsed.netloc}/sitemap.xml"
    if default_sitemap not in candidates:
        candidates.append(default_sitemap)
    for sm_url in candidates:
        try:
            resp = requests.get(sm_url, timeout=6)
            if resp.status_code == 200 and ('<urlset' in resp.text or '<sitemapindex' in resp.text):
                return {'exists': True, 'url': sm_url}
        except requests.exceptions.RequestException:
            continue
    return {'exists': False, 'url': default_sitemap}


def analyze_headings(soup):
    headings = {}
    for level in range(1, 7):
        tag = f'h{level}'
        found = soup.find_all(tag)
        headings[tag] = [h.get_text(strip=True) for h in found if h.get_text(strip=True)]
    return headings


def analyze_images(soup, base_url):
    images = soup.find_all('img')
    total = len(images)
    missing_alt = [img.get('src', '') for img in images if not img.get('alt', '').strip()]
    return {
        'total_images': total,
        'images_missing_alt': len(missing_alt),
        'missing_alt_samples': missing_alt[:10],
    }


def analyze_links(soup, base_url):
    domain = _get_domain(base_url)
    internal, external = [], []
    for a in soup.find_all('a', href=True):
        href = a['href'].strip()
        if not href or href.startswith('#') or href.startswith('mailto:') or href.startswith('tel:'):
            continue
        full = urljoin(base_url, href)
        link_domain = _get_domain(full)
        if link_domain == domain:
            internal.append(full)
        else:
            external.append(full)
    return {
        'internal_count': len(internal),
        'external_count': len(external),
        'internal_sample': list(dict.fromkeys(internal))[:15],
        'external_sample': list(dict.fromkeys(external))[:15],
    }


def analyze_meta(soup):
    title_tag = soup.find('title')
    title = title_tag.get_text(strip=True) if title_tag else ''

    desc_tag = soup.find('meta', attrs={'name': re.compile('^description$', re.I)})
    description = desc_tag.get('content', '').strip() if desc_tag else ''

    canonical_tag = soup.find('link', attrs={'rel': re.compile('canonical', re.I)})
    canonical = canonical_tag.get('href', '') if canonical_tag else ''

    viewport_tag = soup.find('meta', attrs={'name': re.compile('^viewport$', re.I)})
    has_viewport = bool(viewport_tag)

    robots_meta_tag = soup.find('meta', attrs={'name': re.compile('^robots$', re.I)})
    robots_meta = robots_meta_tag.get('content', '') if robots_meta_tag else ''
    is_noindex = 'noindex' in robots_meta.lower()

    return {
        'title': title,
        'title_length': len(title),
        'description': description,
        'description_length': len(description),
        'canonical': canonical,
        'has_viewport_meta': has_viewport,
        'robots_meta': robots_meta,
        'is_noindex': is_noindex,
    }


def analyze_social_meta(soup):
    og_tags = {tag.get('property'): tag.get('content', '') for tag in soup.find_all('meta', property=re.compile('^og:'))}
    twitter_tags = {tag.get('name'): tag.get('content', '') for tag in soup.find_all('meta', attrs={'name': re.compile('^twitter:')})}
    return {
        'open_graph': og_tags,
        'open_graph_present': len(og_tags) > 0,
        'twitter_card': twitter_tags,
        'twitter_card_present': len(twitter_tags) > 0,
    }


def analyze_structured_data(soup):
    ld_json_blocks = soup.find_all('script', attrs={'type': 'application/ld+json'})
    microdata_items = soup.find_all(attrs={'itemtype': True})
    return {
        'json_ld_count': len(ld_json_blocks),
        'microdata_count': len(microdata_items),
        'has_structured_data': len(ld_json_blocks) > 0 or len(microdata_items) > 0,
    }


def analyze_content(soup):
    # Strip script/style before extracting visible text
    for tag in soup(['script', 'style', 'noscript']):
        tag.decompose()
    text = soup.get_text(separator=' ', strip=True)
    words = re.findall(r"[A-Za-z']+", text.lower())
    word_count = len(words)

    freq = {}
    for w in words:
        if w in STOPWORDS or len(w) < 3:
            continue
        freq[w] = freq.get(w, 0) + 1
    top_keywords = sorted(freq.items(), key=lambda x: x[1], reverse=True)[:10]
    top_keywords = [{'keyword': k, 'count': v, 'density_pct': round((v / word_count) * 100, 2) if word_count else 0} for k, v in top_keywords]

    readability = None
    if textstat and word_count > 20:
        try:
            readability = {
                'flesch_reading_ease': round(textstat.flesch_reading_ease(text), 2),
                'flesch_kincaid_grade': round(textstat.flesch_kincaid_grade(text), 2),
            }
        except Exception:
            readability = None

    return {
        'word_count': word_count,
        'top_keywords': top_keywords,
        'readability': readability,
    }


def analyze_performance(resp, elapsed):
    page_size_kb = round(len(resp.content) / 1024, 2)
    return {
        'response_time_ms': round(elapsed * 1000, 1),
        'page_size_kb': page_size_kb,
        'status_code': resp.status_code,
        'content_type': resp.headers.get('Content-Type', ''),
        'server': resp.headers.get('Server', 'Unknown'),
        'gzip_or_compressed': resp.headers.get('Content-Encoding', '') in ('gzip', 'br', 'deflate'),
    }


def run_full_analysis(url):
    """
    Orchestrates the full crawl + analysis of a single URL.
    Returns a fully structured dict report (raw, pre-scoring).
    """
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url

    resp, elapsed, redirect_chain = fetch_url(url)
    final_url = resp.url
    is_https = urlparse(final_url).scheme == 'https'

    soup = BeautifulSoup(resp.text, 'lxml')

    robots = check_robots_txt(final_url)
    sitemap = check_sitemap(final_url, declared_sitemaps=list(robots.get('sitemaps_declared', [])))

    report = {
        'requested_url': url,
        'final_url': final_url,
        'redirected': len(redirect_chain) > 0,
        'redirect_chain': redirect_chain,
        'https': is_https,
        'meta': analyze_meta(soup),
        'headings': analyze_headings(soup),
        'images': analyze_images(soup, final_url),
        'links': analyze_links(soup, final_url),
        'robots_txt': robots,
        'sitemap': sitemap,
        'structured_data': analyze_structured_data(soup),
        'social_meta': analyze_social_meta(soup),
        'content': analyze_content(soup),
        'performance': analyze_performance(resp, elapsed),
    }
    return report
