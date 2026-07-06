"""
scoring.py
----------
Converts a raw crawl report (from crawler.py) into 4 category scores
(0-100 each) plus a weighted overall score (0-100).

Scoring is rule-based and fully transparent (see README's "SEO Scoring
Explanation" section for the full written breakdown of every rule below).
"""


def _clamp(value, lo=0, hi=100):
    return max(lo, min(hi, value))


def score_technical(report):
    """Technical SEO score: HTTPS, robots.txt, sitemap, canonical,
    indexability, structured data, mobile viewport. Each check is
    weighted and summed out of 100."""
    score = 0
    checks = {}

    checks['https'] = report['https']
    score += 20 if report['https'] else 0

    checks['robots_txt_exists'] = report['robots_txt']['exists']
    score += 10 if report['robots_txt']['exists'] else 0

    checks['robots_not_blocking'] = not report['robots_txt']['disallows_all']
    score += 10 if not report['robots_txt']['disallows_all'] else 0

    checks['sitemap_exists'] = report['sitemap']['exists']
    score += 15 if report['sitemap']['exists'] else 0

    checks['canonical_present'] = bool(report['meta']['canonical'])
    score += 15 if report['meta']['canonical'] else 0

    checks['indexable'] = not report['meta']['is_noindex']
    score += 15 if not report['meta']['is_noindex'] else 0

    checks['mobile_viewport'] = report['meta']['has_viewport_meta']
    score += 10 if report['meta']['has_viewport_meta'] else 0

    checks['structured_data'] = report['structured_data']['has_structured_data']
    score += 5 if report['structured_data']['has_structured_data'] else 0

    return _clamp(score), checks


def score_onpage(report):
    """On-page SEO score: title length, meta description length,
    single H1, heading order, image alt coverage, link balance."""
    score = 0
    checks = {}
    meta = report['meta']
    headings = report['headings']
    images = report['images']
    links = report['links']

    title_len = meta['title_length']
    good_title = 10 <= title_len <= 60
    checks['title_length_ok (10-60 chars)'] = good_title
    score += 20 if good_title else (10 if title_len > 0 else 0)

    desc_len = meta['description_length']
    good_desc = 50 <= desc_len <= 160
    checks['meta_description_length_ok (50-160 chars)'] = good_desc
    score += 20 if good_desc else (10 if desc_len > 0 else 0)

    h1_count = len(headings.get('h1', []))
    checks['single_h1'] = h1_count == 1
    score += 15 if h1_count == 1 else (5 if h1_count > 1 else 0)

    has_subheadings = any(len(headings.get(f'h{i}', [])) > 0 for i in range(2, 4))
    checks['has_subheadings'] = has_subheadings
    score += 10 if has_subheadings else 0

    total_images = images['total_images']
    if total_images == 0:
        alt_ratio = 1.0
    else:
        alt_ratio = 1 - (images['images_missing_alt'] / total_images)
    checks['alt_tag_coverage_pct'] = round(alt_ratio * 100, 1)
    score += round(20 * alt_ratio)

    checks['has_internal_links'] = links['internal_count'] > 0
    score += 10 if links['internal_count'] > 0 else 0

    checks['has_external_links'] = links['external_count'] > 0
    score += 5 if links['external_count'] > 0 else 0

    return _clamp(score), checks


def score_performance(report):
    """Performance score based on response time and page weight
    (proxy metrics — a full Lighthouse/Core Web Vitals run can be
    plugged in via analyzer/lighthouse_runner.py, see README)."""
    perf = report['performance']
    score = 0
    checks = {}

    rt = perf['response_time_ms']
    if rt <= 500:
        rt_score = 40
    elif rt <= 1000:
        rt_score = 30
    elif rt <= 2000:
        rt_score = 20
    elif rt <= 4000:
        rt_score = 10
    else:
        rt_score = 0
    checks['response_time_ms'] = rt
    score += rt_score

    size = perf['page_size_kb']
    if size <= 500:
        size_score = 30
    elif size <= 1000:
        size_score = 22
    elif size <= 2000:
        size_score = 12
    else:
        size_score = 5
    checks['page_size_kb'] = size
    score += size_score

    checks['compression_enabled'] = perf['gzip_or_compressed']
    score += 20 if perf['gzip_or_compressed'] else 0

    checks['status_code_ok'] = perf['status_code'] == 200
    score += 10 if perf['status_code'] == 200 else 0

    return _clamp(score), checks


def score_content(report):
    """Content quality score: word count, keyword focus, readability."""
    content = report['content']
    score = 0
    checks = {}

    wc = content['word_count']
    if wc >= 600:
        wc_score = 40
    elif wc >= 300:
        wc_score = 28
    elif wc >= 100:
        wc_score = 15
    else:
        wc_score = 5
    checks['word_count'] = wc
    score += wc_score

    top_kw = content['top_keywords']
    if top_kw:
        top_density = top_kw[0]['density_pct']
        # Ideal keyword density ~1-3%; too high suggests keyword stuffing
        if 0.5 <= top_density <= 3.5:
            kw_score = 30
        elif top_density < 0.5:
            kw_score = 18
        else:
            kw_score = 10
    else:
        kw_score = 0
        top_density = 0
    checks['top_keyword_density_pct'] = top_density
    score += kw_score

    readability = content.get('readability')
    if readability:
        fre = readability['flesch_reading_ease']
        # 60-70 = plain English (ideal for web content)
        if 50 <= fre <= 80:
            read_score = 30
        elif 30 <= fre < 50 or 80 < fre <= 90:
            read_score = 20
        else:
            read_score = 10
        checks['flesch_reading_ease'] = fre
    else:
        read_score = 15  # neutral if not computable
        checks['flesch_reading_ease'] = None
    score += read_score

    return _clamp(score), checks


WEIGHTS = {
    'technical': 0.30,
    'onpage': 0.30,
    'performance': 0.20,
    'content': 0.20,
}


def compute_scores(report):
    tech_score, tech_checks = score_technical(report)
    onpage_score, onpage_checks = score_onpage(report)
    perf_score, perf_checks = score_performance(report)
    content_score, content_checks = score_content(report)

    overall = (
        tech_score * WEIGHTS['technical']
        + onpage_score * WEIGHTS['onpage']
        + perf_score * WEIGHTS['performance']
        + content_score * WEIGHTS['content']
    )

    return {
        'technical_score': tech_score,
        'onpage_score': onpage_score,
        'performance_score': perf_score,
        'content_score': content_score,
        'overall_score': round(overall, 1),
        'score_breakdown': {
            'technical': tech_checks,
            'onpage': onpage_checks,
            'performance': perf_checks,
            'content': content_checks,
            'weights_used': WEIGHTS,
        },
    }
