"""Bygger de statiska sidorna från innehållet i tools/extracted/.

Innehållet kommer ordagrant från Framer-exporten (se extract.py), men
markupen är handskriven och delas mellan sidorna: samma sidhuvud, sidfot,
knappar och typografi överallt.

    python3 tools/extract.py pages/*.html   # innehåll -> tools/extracted/
    python3 tools/build.py                  # sidor -> *.html
"""
import hashlib
import json, os, re, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'tools', 'extracted')

SITE = 'https://www.nasps.se/'   # för absoluta adresser i og:image

# Språk. Engelska ligger på rotadressen, svenska under /sv/.
SPRÅK = [
    {'kod': 'en', 'prefix': '', 'namn': 'English', 'html_lang': 'en'},
    {'kod': 'sv', 'prefix': 'sv/', 'namn': 'Svenska', 'html_lang': 'sv'},
]

LANG = SPRÅK[0]          # vilket språk som renderas just nu
ORDLISTA = {}            # källsträng -> översättning för LANG
SAKNADE = set()          # samlas in när ORDLISTA saknar en sträng
SIDKÄLLA = ''            # vilken sida i PAGES som renderas just nu

# Inlägg som får den breda uppställningen: bilden bredvid ingressen och
# brödtexten under båda. Standardmallen ställer bilden i vänsterspalten
# bredvid brödtexten, vilket lämnar högerspalten tom när texten är kort.
BREDA_INLÄGG = {'blog__epd-for-self-drilling-anchor-system',
                'blog__self-drilling-anchor-bolt-technical-parameters'}


def t(text):
    """Översätter en sträng till det språk som renderas.

    Gäller även engelska, där ordlistan används för rättelser i källtexten -
    exempelvis Röda Ulven-sidan, som är skriven på svenska i Framer-exporten.

    Saknas översättningen används originalet, så en ofullständig ordlista ger
    engelsk text i stället för trasig sida. Det som saknas samlas i SAKNADE
    och kan skrivas ut med `python3 tools/build.py --saknade`.
    """
    if not text:
        return text
    if text in ORDLISTA:
        return ORDLISTA[text]
    if LANG['kod'] != 'en':
        SAKNADE.add(text)
    return text


def läs_ordlista(kod):
    path = os.path.join(ROOT, 'tools', 'translations', f'{kod}.json')
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def översätt_block(blocks):
    """Kör allt textinnehåll från Framer-exporten genom ordlistan.

    Görs på datan i stället för i varje mall, så mallarna slipper veta om
    språk. Bilder, länkmål och tabellkomponenter rörs inte.
    """
    for b in walk(blocks):
        if b['type'] == 'text':
            b['html'] = t(b['html'])
        elif b['type'] == 'image' and b.get('alt'):
            b['alt'] = t(b['alt'])
    return blocks

LOGO = 'assets/images/pyaDngF6J38whdYhhBSMKD5Qug.png'

NAV = [('Home', '/'), ('About us', '/about'), ('Products', '/products'), ('Project', '/project'),
       ('News', '/blog')]

FOOTER_LINKS = [
    ('Links', [('Home', '/'), ('About', '/about'), ('Services', '/products')]),
    ('Support', [('Contact us', '/contact'), ('News', '/blog')]),
]

ARROW = ('<svg viewBox="0 0 16 16" fill="none" aria-hidden="true">'
         '<path d="M4.5 11.5 11.5 4.5M11.5 4.5H5.5M11.5 4.5v6" stroke="currentColor" '
         'stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>')


# --------------------------------------------------------------------------
# Hjälpare för det extraherade innehållet
# --------------------------------------------------------------------------

def load(page):
    with open(os.path.join(SRC, page + '.json'), encoding='utf-8') as fh:
        return json.load(fh)


def walk(blocks):
    """Går igenom alla block, även de som ligger inuti länkar."""
    for b in blocks:
        yield b
        if b['type'] == 'link':
            yield from walk(b.get('children', []))


def section(blocks, name, nth=0):
    """Blocken inuti den n:te sektionen med angivet Framer-namn."""
    hits = []
    i = 0
    while i < len(blocks):
        b = blocks[i]
        if b['type'] == 'begin' and b['name'] == name:
            depth, j = 1, i + 1
            while j < len(blocks) and depth:
                if blocks[j]['type'] == 'begin':
                    depth += 1
                elif blocks[j]['type'] == 'end':
                    depth -= 1
                j += 1
            hits.append(blocks[i + 1:j - 1])
            i = j
            continue
        if b['type'] == 'link':
            hits.extend(section(b.get('children', []), name))
        i += 1
    if len(hits) > nth:
        return hits[nth]
    # leta rekursivt en nivå ner
    for b in blocks:
        if b['type'] == 'begin':
            continue
    return []


def section_before(blocks, anchor, name):
    """Den sista gruppen `name` som börjar före gruppen `anchor`.

    Rubriken till ett block ligger strax före blocket självt. Att bara ta
    första träffen på sidan ger fel grupp när samma namn används flera gånger.
    """
    stop = next((i for i, b in enumerate(blocks)
                 if b['type'] == 'begin' and b['name'] == anchor), len(blocks))
    found, i = [], 0
    while i < stop:
        b = blocks[i]
        if b['type'] == 'begin' and b['name'] == name:
            depth, j = 1, i + 1
            while j < len(blocks) and depth:
                if blocks[j]['type'] == 'begin':
                    depth += 1
                elif blocks[j]['type'] == 'end':
                    depth -= 1
                j += 1
            found.append(blocks[i + 1:j - 1])
        i += 1
    return found[-1] if found else []


def deep_section(blocks, *names):
    cur = blocks
    for n in names:
        cur = section(cur, n)
    return cur


def texts(blocks):
    return [b for b in walk(blocks) if b['type'] == 'text']


def images(blocks):
    return [b for b in walk(blocks) if b['type'] == 'image']


def embeds(blocks):
    return [b for b in walk(blocks) if b['type'] == 'embed']


def repeat_blocks(blocks, name):
    """Alla syskonblock med angivet namn, var och en som en egen lista."""
    out, i = [], 0
    while i < len(blocks):
        if blocks[i]['type'] == 'begin' and blocks[i]['name'] == name:
            depth, j = 1, i + 1
            while j < len(blocks) and depth:
                if blocks[j]['type'] == 'begin':
                    depth += 1
                elif blocks[j]['type'] == 'end':
                    depth -= 1
                j += 1
            out.append(blocks[i + 1:j - 1])
            i = j
            continue
        i += 1
    return out


def body(blocks):
    """Sidans innehåll: allt mellan sidhuvudet och sidfoten."""
    out, depth, started = [], 0, False
    i = 0
    while i < len(blocks):
        b = blocks[i]
        if b['type'] == 'begin' and b['name'] == 'Spacer' and not started:
            started = True
            i += 1
            continue
        if not started:
            i += 1
            continue
        if b['type'] == 'begin' and b['name'] in ('Desktop', 'No Padding'):
            depth, j = 1, i + 1
            while j < len(blocks) and depth:
                if blocks[j]['type'] == 'begin':
                    depth += 1
                elif blocks[j]['type'] == 'end':
                    depth -= 1
                j += 1
            i = j
            continue
        out.append(b)
        i += 1
    return out


# --------------------------------------------------------------------------
# Byggstenar
# --------------------------------------------------------------------------

def version(path):
    """Kort innehållshash till fil-URL:er.

    Utan den kan en webbläsare para ihop ny HTML med gammal cachad CSS eller JS,
    och då går layouten sönder på sätt som inte syns i källkoden.
    """
    with open(os.path.join(ROOT, path), 'rb') as fh:
        return hashlib.sha1(fh.read()).hexdigest()[:8]


def asset(src):
    """Rotrelativ sökväg för lokala filer, externa URL:er lämnas orörda."""
    return src if src.startswith(('http://', 'https://', '//')) else '/' + src


def esc(s):
    return (s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def btn(label, href, variant='', block=False, icon=True):
    cls = 'btn'
    if variant:
        cls += f' btn--{variant}'
    if block:
        cls += ' btn--block'
    icon_html = f'<span class="btn__icon">{ARROW}</span>' if icon else ''
    return (f'<a class="{cls}" href="{href}">'
            f'<span class="btn__label t-eyebrow">{t(label)}</span>{icon_html}</a>')


def header_html(current, alt_url=''):
    items = []
    for label, href in NAV:
        aria = ' aria-current="page"' if href == current else ''
        items.append(f'<a class="t-nav" href="{href}"{aria}>{t(label)}</a>')
    andra = next(s for s in SPRÅK if s['kod'] != LANG['kod'])
    växlare = (f'<a class="lang-switch t-nav" href="{alt_url}" lang="{andra["html_lang"]}" '
               f'hreflang="{andra["html_lang"]}" aria-label="{andra["namn"]}">'
               f'{andra["kod"].upper()}</a>') if alt_url else ''
    return f'''  <header class="site-header" data-open="false">
    <div class="site-header__inner">
      <a class="site-logo" href="/" aria-label="NASPS">
        <img src="/{LOGO}" width="2421" height="510" alt="NASPS — Nordic Anchor &amp; Steel Pile Supply AB">
      </a>
      {växlare}
      <button class="nav-toggle" type="button" aria-label="{t('Menu')}" aria-expanded="false"
              aria-controls="site-menu">
        <span></span><span></span><span></span>
      </button>
      <div class="site-header__menu" id="site-menu">
        <nav class="site-nav" aria-label="Main">
          {chr(10).join("          " + i for i in items).strip()}
        </nav>
        <a class="btn btn--boxed" href="/contact">
          <span class="btn__swap t-eyebrow"><span>{t('Contact us')}</span><span aria-hidden="true">{t('Contact us')}</span></span>
        </a>
      </div>
    </div>
    <div class="rule site-header__rule"></div>
  </header>'''


def footer_html():
    cols = []
    for title, links in FOOTER_LINKS:
        items = ''.join(f'<li><a class="t-sm" href="{h}">{t(l)}</a></li>' for l, h in links)
        cols.append(f'''<div class="site-footer__widget">
            <h2 class="t-h6-sm">{t(title)}</h2>
            <ul>{items}</ul>
          </div>''')
    return f'''  <footer class="site-footer">
    <div class="site-footer__inner">
      <div class="rule"></div>
      <div class="site-footer__main">
        <div class="site-footer__brand">
          <a class="site-logo" href="/" aria-label="NASPS">
            <img src="/{LOGO}" width="2421" height="510" alt="NASPS — Nordic Anchor &amp; Steel Pile Supply AB">
          </a>
          {btn('Drop us a line', '/contact')}
        </div>
        <div class="site-footer__links">
          {''.join(cols)}
        </div>
      </div>
      <div class="rule"></div>
      <p class="t-sm">{t('Copyright: © 2026 NASPS. All Rights Reserved.')}</p>
    </div>
  </footer>'''


def cta_html(blocks):
    """Den mörka kontaktsektionen längst ned på sidan."""
    cta = section(blocks, 'CTA')
    if not cta:
        return ''
    img = images(cta)
    src = asset(img[0]['src']) if img else ''
    tx = texts(cta)
    kicker = tx[0]['html'] if tx else 'Get in Touch with NASPS'
    heading = tx[1]['html'] if len(tx) > 1 else ''
    lead = tx[2]['html'] if len(tx) > 2 else ''
    lead_html = f'<p class="t-body">{lead}</p>' if lead else ''
    return f'''  <section class="band">
    <div class="band__frame" data-parallax>
      <img class="band__bg" src="{src}" alt="" loading="lazy">
    </div>
    <div class="band__cover">
      <div class="band__inner">
        <div class="cta__title">
          <p class="t-body">{kicker}</p>
          <h2 class="t-h2">{heading}</h2>
          {lead_html}
        </div>
        {btn('Drop us a line', '/contact', variant='red')}
      </div>
    </div>
  </section>'''


def load_specs():
    """Storlekstabellerna hämtade från nasps.se, se tools/scrape_specs.py.

    Nycklas på flikarnas etiketter i stället för sidnamn, så att den som
    renderar en embed kan slå upp rätt data utan att veta vilken sida den
    tillhör.
    """
    path = os.path.join(SRC, 'specs.json')
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as fh:
        return {tuple(flikar): flikar for flikar in json.load(fh).values()}


SPECS = load_specs()


def spec_html(html):
    """Bygger om storleksflikarna så att alla storlekar finns med.

    Framer-exporten innehöll bara den storlek som var server-renderad. Saknas
    hämtad data faller vi tillbaka på exportens markup.
    """
    etiketter = re.findall(r'<button class="tdt-tab[^"]*"[^>]*>([^<]*)</button>', html)
    flikar = SPECS.get(tuple(etiketter))
    if not flikar:
        return wrap_tables(html)

    stil = re.search(r'<style>.*?</style>', html, re.S)
    knappar = ''.join(
        f'<button class="tdt-tab{" active" if i == 0 else ""}" type="button" '
        f'data-size="{esc(namn)}">{namn}</button>'
        for i, namn in enumerate(flikar))
    paneler = ''.join(
        f'<div class="tdt-panel" data-size="{esc(namn)}"{"" if i == 0 else " hidden"}>'
        f'{wrap_tables(markup)}</div>'
        for i, (namn, markup) in enumerate(flikar.items()))
    return (f'{stil.group(0) if stil else ""}<div class="tdt-root">'
            f'<div class="tdt-tabs">{knappar}</div>{paneler}</div>')


def wrap_tables(html):
    """Tabellerna i produktkomponenterna får en scrollbar behållare på små skärmar."""
    return re.sub(r'(<table\b.*?</table>)', r'<div class="table-scroll">\1</div>', html, flags=re.S)


def video_html(blk):
    """YouTube-fasad: miniatyr som byts mot en iframe först vid klick."""
    return f'''<div class="video" data-video="{blk['id']}">
          <img src="{blk['thumb']}" alt="" loading="lazy">
          <button class="video__play" type="button" aria-label="Play video">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l11-6.5z" fill="currentColor"/></svg>
          </button>
        </div>'''


def eyebrow(block, light=False):
    """Rubriketiketten med prickmarkör. Behåller källans typografiklass."""
    if isinstance(block, dict):
        label, style = block['html'], 't-' + block['style']
    else:
        label, style = block, 't-eyebrow'
    cls = 'eyebrow eyebrow--light' if light else 'eyebrow'
    return f'<p class="{cls} {style}"><span class="eyebrow__dot"></span>{label}</p>'


def page_head(kicker, heading, paragraphs, level='t-h2', tag='h1', center=False, button=None):
    cls = 'page-head page-head--center' if center else 'page-head'
    parts = [f'<div class="{cls}">', '<div class="page-head__title">']
    if kicker:
        parts.append(eyebrow(kicker))
    parts.append(f'<{tag} class="{level}">{heading}</{tag}>')
    parts.append('</div>')
    for p in paragraphs:
        parts.append(f'<p class="t-body">{p}</p>')
    if button:
        parts.append(button)
    parts.append('</div>')
    return ''.join(parts)


def språkprefix(html):
    """Lägger språkets prefix på interna sidlänkar: /about -> /sv/about.

    Görs centralt i stället för vid varje anropsställe, så mallarna kan skriva
    /about rakt av. Filsökvägar hoppas över - de ligger i roten oavsett språk.
    Språkväxlarens länk pekar på det andra språket och märks med ~ för att
    slippa prefixet.
    """
    if not LANG['prefix']:
        return html.replace('href="~', 'href="')

    def prefixa(m):
        adress = m.group(1)
        if adress.startswith(('/assets/', '/styles.css', '/script.js')):
            return m.group(0)
        return f'href="/{LANG["prefix"]}{adress.lstrip("/")}"'

    html = re.sub(r'href="(/[^"]*)"', prefixa, html)
    return html.replace('href="~', 'href="')


def ta_bort_externa_länkar(html):
    """Gör utgående länkar till vanlig text, men behåller texten.

    Sajten ska inte länka vidare till andra webbplatser. Framer-källan har
    exempelvis en länk till sinorockco.com mitt i en produkttext. mailto: och
    tel: berörs inte - de öppnar e-post respektive telefon, inte en annan sajt.
    """
    return re.sub(r'<a\b[^>]*href="https?://[^"]*"[^>]*>(.*?)</a>', r'\1', html, flags=re.S)


def relative_urls(html, depth):
    """Alla interna adresser blir relativa till sidan.

    Sajten måste kunna ligga i en underkatalog - GitHub Pages publicerar den
    som /nasps/ - och då pekar en rotrelativ länk som /about på domänroten i
    stället för på sajten. Relativa adresser fungerar oavsett var sajten ligger.

    Mallarna skriver /about internt; omskrivningen sker här, på ett ställe.
    """
    up = '../' * depth
    for attr in ('src', 'href'):
        # Startsidan först - annars gör den generella regeln href="/" till href=""
        html = html.replace(f'{attr}="/"', f'{attr}="{up or "./"}"')
        html = html.replace(f'{attr}="/', f'{attr}="{up}')
    return html


def document(title, description, canonical, main, current, og_image=None, base='/', footer=True,
             depth=0, sida=''):
    # Sociala förhandsvisningar kräver absoluta adresser, så den hängs på samma
    # domän som canonical redan pekar ut i stället för att bli sidrelativ.
    og = SITE + (og_image or 'assets/images/mDnzXLO8w8dvYWNOeqpLuWrdak.png')
    # Framer-exportens relativa länkar -> rotrelativa, rena URL:er
    main = main.replace('href="./"', 'href="/"').replace('href="./', f'href="{base}')
    main = main.replace('href="../"', 'href="/"').replace('href="../', 'href="/')
    main = ta_bort_externa_länkar(main)

    # Canonical och hreflang pekar på den publicerade domänen, ett par per språk
    kanonisk = SITE + LANG['prefix'] + sida
    hreflang = '\n'.join(
        f'  <link rel="alternate" hreflang="{sp["html_lang"]}" href="{SITE}{sp["prefix"]}{sida}">'
        for sp in SPRÅK)
    hreflang += f'\n  <link rel="alternate" hreflang="x-default" href="{SITE}{sida}">'
    # Språkväxlarens mål: samma sida i det andra språket. ~ hindrar att den
    # får språkprefixet i språkprefix().
    andra = next(sp for sp in SPRÅK if sp['kod'] != LANG['kod'])
    alt_url = '~/' + andra['prefix'] + sida
    page = f'''<!doctype html>
<html lang="{LANG['html_lang']}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(description)}">
  <link rel="canonical" href="{kanonisk}">
{hreflang}
  <link rel="icon" href="/assets/images/T3ZUxEdOhiSFrf9m5g33PWyCt4.png">
  <meta property="og:type" content="website">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(description)}">
  <meta property="og:url" content="{kanonisk}">
  <meta property="og:image" content="{og}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{esc(title)}">
  <meta name="twitter:description" content="{esc(description)}">
  <meta name="twitter:image" content="{og}">
  <link rel="preload" href="/assets/fonts/plus-jakarta-sans-latin.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="/styles.css?v={version('styles.css')}">
</head>
<body>
{header_html(current, alt_url)}
  <main>
{main}
  </main>
{footer_html() if footer else ''}
  <script src="/script.js?v={version('script.js')}"></script>
</body>
</html>
'''
    return relative_urls(språkprefix(page), depth)


def section_wrap(inner, extra='', flush=False):
    cls = 'section'
    if flush:
        cls += ' section--flush'
    if extra:
        cls += ' ' + extra
    return f'''  <section class="{cls}">
    <div class="section__inner">
{inner}
    </div>
  </section>'''


# --------------------------------------------------------------------------
# Sidmallar
# --------------------------------------------------------------------------

# Startsidans huvudbild ersätter den från Framer-exporten: borrigg på
# byggarbetsplats, nedskalad till 2400 px.
HERO_IMAGE = 'assets/images/hero-grk-piling-rig.jpg'


def render_index(b):
    hero = section(b, 'Hero')
    ht = texts(deep_section(hero, 'Hero Title', 'Title'))
    icon = images(deep_section(hero, 'Hero Title', 'Title'))
    aside = texts(deep_section(hero, 'Hero Title', 'Content'))
    media = section(hero, 'Desktop/01')
    card = texts(section(media, 'Content'))

    line1 = ht[0]['html'] if ht else ''
    line2 = ht[1]['html'] if len(ht) > 1 else ''
    icon_html = (f'<img class="hero__title-icon" src="{asset(icon[0]["src"])}" alt="" '
                 f'width="{icon[0]["w"]}" height="{icon[0]["h"]}">') if icon else ''

    hero_html = f'''      <div class="hero__top">
        <div class="hero__title">
          <h1 class="t-h2 hero__heading">
            <span class="hero__line">{line1} {icon_html}</span>
            <span class="hero__line">{line2}</span>
          </h1>
        </div>
        <div class="hero__aside">
          <p class="t-body">{aside[0]['html'] if aside else ''}</p>
          {btn('View Projects', '/project', block=True)}
        </div>
      </div>
      <div class="hero__media">
        <img src="{asset(HERO_IMAGE)}" width="2400" height="1600" alt="">
        <div class="hero__card">
          <div class="hero__card-head">
            {eyebrow(card[0])}
            <h2 class="t-h3">{card[1]['html']}</h2>
          </div>
          <p class="t-sm">{card[2]['html']}</p>
        </div>
      </div>'''

    quote_sec = section(b, 'Quote Section')
    qimg = images(quote_sec)[0]
    quote = texts(quote_sec)[0]['html']
    quote_html = f'''  <section class="band">
    <div class="band__frame" data-parallax>
      <img class="band__bg" src="{asset(qimg["src"])}" alt="" loading="lazy">
    </div>
    <div class="band__cover">
      <div class="band__inner">
        <blockquote class="quote t-h6">{quote}</blockquote>
      </div>
    </div>
  </section>'''

    svc = section(b, 'Our Service')
    kicker = texts(deep_section(svc, 'Title Section'))[0]

    main = '\n'.join([
        section_wrap(hero_html),
        quote_html,
        section_wrap(showcase_html(kicker), extra='showcase-section'),
        team_section(b),
        cta_html(b),
    ])
    return main


# Produktkarusellen på startsidan är scrollstyrd och finns inte i den
# server-renderade exporten. Texter, bilder och länkar är avlästa från den
# publicerade sidan (nasps.se) i tur och ordning.
SHOWCASE = [
    {
        'num': '01',
        'name': 'HTP Roller 400',
        'lead': 'Excavator crab to handle and thread casings and rods. Gripping and pipe '
                'rotation in one attachment, operated through the excavator or by remote radio.',
        'desc': 'HTP Roller 400 is an attachment for handling drilled piles and drill rods, and '
                'for making threaded pile connections. Torque 5500 Nm at 310 bar, jaw opening '
                '800 mm and a maximum handling load of 2500 kg.',
        'img': 'assets/images/htp-roller-400.jpg',
        'photo': True,
        'href': '/product-htp-roller-400',
    },
    {
        'num': '02',
        'name': 'Dai Prà Mixing and Injection Plants',
        'lead': 'Grouting plants from the Italian manufacturer Dai Prà — turbo mixer, agitator '
                'and injection pump assembled as one unit, from compact site units to fully '
                'automatic stations with datalogger. NASPS supplies, commissions and services '
                'them in the Nordics.',
        'desc': 'Turbo mixers from 150 to 1000 litres, agitators from 300 to 1000, and '
                'injection pumps up to 215 l/min and 120 bar. The datalogger records dosing, '
                'mix ratio and pumping per work location and stops the injection at a set '
                'pressure or volume, which gives documentation and traceability straight out '
                'of the plant.',
        'img': 'assets/images/daipra-plant-100.jpg',
        'photo': True,
        'href': '/product-dai-pra-injection-plants',
    },
    {
        'num': '03',
        'name': 'MAIT Drill - DTH1220',
        'lead': 'Drilling rigs from the Italian manufacturer MAIT, building rigs since 1952. The '
                'DTH1220 is made for large-diameter DTH piling and interlocked casing walls up to '
                '1220 mm, and the MDT range covers micropiles, anchors, jet grouting, geothermal '
                'wells and tunnelling.',
        'desc': 'The DTH1220 has a 120 kNm rotary head, 800 kN extraction force and a mast that '
                'inclines ±18.3° and moves 1 m sideways and 2 m vertically without changing the '
                'drilling angle. The rotary head tilts to take rods and casings of up to 18 m.',
        'img': 'assets/images/mait-dth1220-railway.jpg',
        'photo': True,
        'href': '/product-mait-dth1220',
    },
    {
        'num': '04',
        'name': 'MAIT Drill - MDT 230 B',
        'lead': 'A 23-tonne multipurpose rig from MAIT’s MDT range, built for every drilling '
                'technique including jet grouting. The rotary head gives 32 kNm, and the mast '
                'reaches 30 m depth in a single stroke.',
        'desc': 'The MDT 230 B drills micropiles, anchors and jet grouting columns with a 6.7 m '
                'feed stroke, 10.5 m with a mast extension. Feed and pullback force are 100 kN, '
                'and the clamps hold casings up to 610 mm.',
        'img': 'assets/images/mait-mdt230b-cutout.png',
        'href': '/product-mait-mdt230b',
    },
    {
        'num': '05',
        'name': 'R Thread Self Drilling Anchor Bolt System',
        'lead': 'R thread self drilling anchor bolt system performs drilling, grouting &amp; '
                'anchoring in one step. Easy to process and no risks of drill hole collapse. '
                'Suitable for unstable conditions.',
        'desc': 'R thread self drilling anchor bolt system is composed by hollow rock bolt, '
                'anchor nut, anchor plate, anchor coupler, drill bit, centralizer, and the '
                'hollow anchor bars can be cut and lengthened by coupling on request.',
        'img': 'assets/images/Pbk4MyEU538FtAGhuWR6brBHfUA.png',
        'href': '/product-r-thread',
    },
    {
        'num': '06',
        'name': 'T thread self drilling hollow rock bolt',
        'lead': 'T thread self-drilling rock bolts, a wide range of diameter, and more powerful '
                'support. Widely used in complicated, loose, narrow spaces and broken '
                'geological conditions.',
        'desc': 'Revolutionizing outdoor realms with visionary design, seamlessly blending '
                'aesthetics and functionality to create immersive and purpose-driven spaces '
                'that redefine the outdoor experience, setting new standards in outdoor living.',
        'img': 'assets/images/RvwDomKxByGKMr4EPsmiL3lN5HM.png',
        'href': '/product-t-thread',
    },
    {
        # Punkten finns i listan på originalet men har inget eget läge.
        'num': '07',
        'name': 'Stainless Steel Self Drilling Anchor Bolt',
        'inert': True,
    },
    {
        'num': '08',
        'name': 'Hot-dip Galvanizing Rock Bolts System',
        'lead': 'R thread self drilling anchor bolt system performs drilling, grouting &amp; '
                'anchoring in one step. Easy to process and no risks of drill hole collapse. '
                'Suitable for unstable conditions.',
        'desc': 'Immerse the derusted anchor bar and accessories in liquid zinc for a certain '
                'time, so that the atoms can penetrate and diffuse each other, thereby forming '
                'an iron-zinc alloy layer, which is dense, uniform, firmly bonded, bright and '
                'corrosion resistant.',
        'img': 'assets/images/q3MHkbqyl6MBS2NLtkOTD6ZnSTE.png',
        'href': '/product-hot-dip',
    },
    {
        'num': '09',
        'name': 'Duplex Coating Rock Bolt',
        'lead': 'Duplex coating rock bolt is a supporting method with better anti-corrosion '
                'effect, which combines hot-dip galvanizing method with epoxy coating method '
                'together, which hardens the surface and prevents coating from peeling off.',
        'desc': 'Duplex coating is a combination of hot-dip galvanizing and epoxy coating. '
                'Firstly, product is hot-dip galvanized, and then epoxy powder is sprayed on '
                'the surface. The anchor bolt has better anti-corrosion performance and longer '
                'service life after two kinds of anti-corrosion processes. It can not only '
                'resist ordinary chemical corrosion, but also work in acidic environment and '
                'electrochemical corrosion with stray currents.',
        'img': 'assets/images/Nb9tZClpU1UVSJbUg21yXqFtNKU.png',
        'href': None,
    },
]


def showcase_html(kicker):
    """Scrollstyrd produktkarusell: listan till vänster, aktivt läge till höger."""
    states = [p for p in SHOWCASE if not p.get('inert')]
    heads, arts, panels, items = [], [], [], []
    for i, p in enumerate(states):
        on = ' is-active' if i == 0 else ''
        heads.append(f'<div class="showcase__state{on}" data-state="{i}">'
                     f'<h2 class="t-h2">{p["name"]}</h2>'
                     f'<p class="t-body">{t(p["lead"])}</p></div>')
        fit = ' showcase__art--photo' if p.get('photo') else ''
        arts.append(f'<img class="showcase__art{fit} showcase__state{on}" data-state="{i}" '
                    f'src="/{p["img"]}" alt="" loading="lazy">')
        cta = btn('Read more', p['href'], block=True) if p['href'] else ''
        panels.append(f'<div class="showcase__state{on}" data-state="{i}">'
                      f'<h3 class="t-h6">{p["name"]}</h3>'
                      f'<p class="t-body">{t(p["desc"])}</p>{cta}</div>')

    index = 0
    for p in SHOWCASE:
        if p.get('inert'):
            items.append(f'<span class="showcase__item"><span class="t-h6-sm">{p["name"]}</span></span>')
            continue
        on = ' is-active' if index == 0 else ''
        items.append(f'<button class="showcase__item{on}" type="button" data-goto="{index}">'
                     f'<span class="t-h6-sm">{p["name"]}</span>'
                     f'<span class="showcase__num t-sm">{p["num"]}</span></button>')
        index += 1

    return f'''      <div class="showcase" data-showcase data-steps="{len(states)}">
        <div class="showcase__body">
          <div class="showcase__col">
            <div class="showcase__intro">
              {eyebrow(kicker)}
              {''.join(heads)}
            </div>
            <div class="showcase__list">{''.join(items)}</div>
          </div>
          <div class="showcase__media">
            <div class="showcase__arts">{''.join(arts)}</div>
            <div class="showcase__panel">{''.join(panels)}</div>
          </div>
        </div>
      </div>'''


def team_section(b, narrow=False):
    team = section(b, 'Team List')
    if not team:
        return ''
    title = texts(section_before(b, 'Team List', 'Title'))
    cards = []
    for link in [l for l in team if l['type'] == 'link']:
        img = images(link.get('children', []))
        tx = texts(link.get('children', []))
        src = f'/{img[0]["src"]}' if img else ''
        cards.append(f'''<div class="team__card">
            <img src="{src}" alt="{esc(tx[0]['html'])}" loading="lazy">
            <div class="team__meta">
              <h3 class="t-h6-sm">{tx[0]['html']}</h3>
              <p class="t-xs muted">{tx[1]['html']}</p>
              <p class="t-xs"><a href="mailto:{tx[2]['html']}">{tx[2]['html']}</a></p>
            </div>
          </div>''')
    inner = f'''      <div class="page-head">
        <div class="page-head__title">
          {eyebrow(title[0])}
          <h2 class="t-h2">{title[1]['html']}</h2>
        </div>
      </div>
      <div class="team">
        {''.join(cards)}
      </div>'''
    return section_wrap(inner, extra='team-section--narrow' if narrow else 'team-section')


def render_about(b):
    head = deep_section(b, 'Page Title', 'Page Title')
    tx = texts(head)
    link = [l for l in walk(section(b, 'Page Title')) if l['type'] == 'link'][0]
    kicker = tx[0]['html']
    heading = tx[1]['html']
    paras = [t['html'] for t in tx[2:]]
    head_html = '      ' + page_head(kicker, heading, paras,
                                     button=btn('View our projects', '/project'))
    return '\n'.join([section_wrap(head_html), team_section(b, narrow=True)])


def render_project(b):
    head = deep_section(b, 'Page Title', 'Page Title')
    tx = texts(head)
    head_html = '      ' + page_head(tx[0], tx[1]['html'], [t['html'] for t in tx[2:]])

    cards = []
    for item in [x for x in walk(section(b, 'Project List')) if x['type'] == 'link' and x.get('name') == 'Project Image']:
        img = images(item.get('children', []))[0]
        cards.append((item['href'], img))
    metas = []
    for card in section(b, 'Project List'):
        pass
    # år och titel ligger i "Project Description"
    descs = []
    blocks = section(b, 'Project List')
    i = 0
    while i < len(blocks):
        if blocks[i]['type'] == 'begin' and blocks[i]['name'] == 'Variant 1':
            depth, j = 1, i + 1
            while j < len(blocks) and depth:
                if blocks[j]['type'] == 'begin':
                    depth += 1
                elif blocks[j]['type'] == 'end':
                    depth -= 1
                j += 1
            descs.append(blocks[i + 1:j - 1])
            i = j
            continue
        i += 1

    html = []
    for chunk in descs:
        link = [l for l in walk(chunk) if l['type'] == 'link' and l.get('name') == 'Project Image'][0]
        img = images(link.get('children', []))[0]
        tx = texts(section(chunk, 'Project Description'))
        href = link['href'].replace('./', '/')
        html.append(f'''<article class="card">
          <a class="card__media" href="{href}"><img src="{asset(img["src"])}" alt="{esc(tx[1]['html'])}" loading="lazy"></a>
          <div class="card__body">
            <p class="card__meta t-xs">{tx[0]['html']}</p>
            <h2 class="t-h6-sm"><a href="{href}">{tx[1]['html']}</a></h2>
          </div>
          {btn('View project', href)}
        </article>''')

    return section_wrap(head_html + f'\n      <div class="cards">{"".join(html)}</div>')


def render_blog(b):
    latest = section(b, 'Latest Blog')
    head = deep_section(latest, 'Page Title')
    tx = texts(head)
    head_html = '      ' + page_head(tx[0], tx[1]['html'], [t['html'] for t in tx[2:]])

    posts, blocks, i = [], latest, 0
    while i < len(blocks):
        if blocks[i]['type'] == 'begin' and blocks[i]['name'] == 'Variant 1':
            depth, j = 1, i + 1
            while j < len(blocks) and depth:
                if blocks[j]['type'] == 'begin':
                    depth += 1
                elif blocks[j]['type'] == 'end':
                    depth -= 1
                j += 1
            posts.append(blocks[i + 1:j - 1])
            i = j
            continue
        i += 1

    cards = []
    for chunk in posts:
        link = [l for l in walk(chunk) if l['type'] == 'link' and l.get('name') == 'Post Image'][0]
        img = images(link.get('children', []))[0]
        content = section(chunk, 'Post Content')
        tx = texts(content)
        href = url(link['href'])
        title = t(re.sub(r'</?a[^>]*>', '', tx[1]['html']))
        cards.append(f'''<article class="card">
          <a class="card__media" href="{href}"><img src="{asset(img["src"])}" alt="{esc(title)}" loading="lazy"></a>
          <div class="card__body">
            <p class="card__meta t-xs">{tx[0]['html']}</p>
            <h2 class="t-h6-sm"><a href="{href}">{title}</a></h2>
            <p class="card__excerpt t-xs">{tx[-1]['html']}</p>
          </div>
        </article>''')

    return section_wrap(head_html + f'\n      <div class="cards">{"".join(cards)}</div>')


def render_contact(b):
    main = deep_section(b, 'Page Title', 'Main')
    head = deep_section(main, 'Page Title')
    tx = texts(head)
    head_html = page_head(tx[0], tx[1]['html'], [t['html'] for t in tx[2:]],
                          level='t-display')

    cols = []
    for name in ('Location', 'Email', 'Phone'):
        blk = section(main, name)
        t = texts(blk)
        value = t[2]['html']
        if name == 'Email':
            value = re.sub(r'([\w.+-]+@[\w.-]+)', r'<a href="mailto:\1">\1</a>', value)
        if name == 'Phone':
            value = re.sub(r'(\+[\d ]{6,})', lambda m: f'<a href="tel:{m.group(1).replace(" ", "")}">{m.group(1)}</a>', value)
        cols.append(f'''<div class="case__fact">
            <h2 class="t-h6-sm">{t[0]['html']}</h2>
            <p class="t-sm muted">{t[1]['html']}</p>
            <p class="t-body">{value}</p>
          </div>''')

    inner = f'''      <div class="contact">
        {head_html}
        <div class="case__facts">{''.join(cols)}</div>
      </div>'''
    return section_wrap(inner)


FAQ_FALLBACK = 'Contact us and we will get back to you with the details for your project.'


def render_faq(b):
    main = section(b, 'Main Section')
    head = deep_section(main, 'Page Title')
    tx = texts(head)
    head_html = '      ' + page_head(tx[0], tx[1]['html'], [t['html'] for t in tx[2:]], center=True)

    faq = section(main, 'Faq')
    items, blocks, i = [], faq, 0
    while i < len(blocks):
        if blocks[i]['type'] == 'begin' and blocks[i]['name'] in ('Open', 'Close'):
            state = blocks[i]['name']
            depth, j = 1, i + 1
            while j < len(blocks) and depth:
                if blocks[j]['type'] == 'begin':
                    depth += 1
                elif blocks[j]['type'] == 'end':
                    depth -= 1
                j += 1
            items.append((state, texts(blocks[i + 1:j - 1])))
            i = j
            continue
        i += 1

    html = []
    for n, (state, tx2) in enumerate(items):
        question = tx2[0]['html']
        answer = tx2[1]['html'] if len(tx2) > 1 else t(FAQ_FALLBACK)
        open_ = 'true' if state == 'Open' else 'false'
        html.append(f'''<div class="faq__item" data-open="{open_}">
          <button class="faq__q t-h6-sm" type="button" aria-expanded="{open_}" aria-controls="faq-{n}">
            <span>{question}</span><span class="faq__icon" aria-hidden="true"></span>
          </button>
          <div class="faq__a" id="faq-{n}"><div><p class="t-sm">{answer}</p></div></div>
        </div>''')

    button = texts(section(main, 'Button'))
    inner = f'''{head_html}
      <div class="faq">{''.join(html)}</div>
      <div class="faq__footer">
        <p class="t-h6-sm">{button[0]['html'] if button else 'Still have any questions?'}</p>
        {btn('Contact us', '/contact')}
      </div>'''
    return section_wrap(inner)


def render_legal(b):
    main = section(b, 'Main Section')
    head = deep_section(main, 'Page Title')
    tx = texts(head)
    head_html = '      ' + page_head(tx[0], tx[1]['html'], [t['html'] for t in tx[2:]])

    items, blocks, i = [], section(main, 'Content'), 0
    while i < len(blocks):
        if blocks[i]['type'] == 'begin' and blocks[i]['name'] == 'Item':
            depth, j = 1, i + 1
            while j < len(blocks) and depth:
                if blocks[j]['type'] == 'begin':
                    depth += 1
                elif blocks[j]['type'] == 'end':
                    depth -= 1
                j += 1
            items.append(texts(blocks[i + 1:j - 1]))
            i = j
            continue
        i += 1

    html = []
    for tx2 in items:
        parts = [f'<h2 class="t-h5">{tx2[0]["html"]}</h2>']
        for t in tx2[1:]:
            if t['tag'] in ('ul', 'ol'):
                parts.append(f'<{t["tag"]} class="t-body rich">{t["html"]}</{t["tag"]}>')
            else:
                parts.append(f'<p class="t-body">{t["html"]}</p>')
        html.append(f'<section class="legal__item">{"".join(parts)}</section>')

    return section_wrap(head_html + f'\n      <div class="legal">{"".join(html)}</div>')


def render_404(b):
    tx = texts(section(b, 'Description'))
    return f'''  <section class="section">
    <div class="section__inner">
      <div class="notfound">
        <p class="notfound__code">404</p>
        <h1 class="t-display">{tx[0]['html']}</h1>
        <p class="t-sm muted">{tx[1]['html']}</p>
        {btn('Back to homepage', '/')}
      </div>
    </div>
  </section>'''


def render_case(b):
    top = section(b, 'Project Title')
    main = section(top, 'Main')
    head = deep_section(main, 'Page Title')
    tx = texts(head)
    facts = []
    for name in ('Client', 'Service', 'Year', 'Location'):
        t = texts(section(main, name))
        if len(t) >= 2:
            facts.append(f'<div class="case__fact"><dt class="t-xs">{t[0]["html"]}</dt>'
                         f'<dd class="t-body">{t[1]["html"]}</dd></div>')
    hero_img = images(section(top, 'Image'))
    gallery = images(section(b, 'Content Section'))

    gal = ''.join(f'<img src="{asset(g["src"])}" width="{g["w"]}" height="{g["h"]}" alt="" loading="lazy">'
                  for g in gallery)
    # En liggande huvudbild får en bredare plats och en tätare textspalt
    # bredvid, så att den ryms utan att beskäras till stående format.
    wide = bool(hero_img) and int(hero_img[0]['w']) > int(hero_img[0]['h'])
    hero = (f'<div class="case__media{" case__media--wide" if wide else ""}">'
            f'<img src="{asset(hero_img[0]["src"])}" '
            f'width="{hero_img[0]["w"]}" height="{hero_img[0]["h"]}" alt=""></div>') if hero_img else ''

    inner = f'''      <div class="case__top{" case__top--wide" if wide else ""}">
        <div class="case__main">
          {page_head(tx[0], tx[1]['html'], [t['html'] for t in tx[2:]], level='t-display')}
          <dl class="case__facts">{''.join(facts)}</dl>
          {btn('Drop us a line', '/contact')}
        </div>
        {hero}
      </div>
      <div class="case__gallery">{gal}</div>'''
    return '\n'.join([section_wrap(inner), cta_html(b)])


def render_post(b):
    main = section(b, 'Main Content')
    head = deep_section(main, 'Title', 'Post Title')
    tx = texts(deep_section(head, 'Title'))
    meta = []
    for name in ('Date', 'Author'):
        t = texts(section(head, name))
        if len(t) >= 2:
            meta.append(f'<div><dt class="t-sm muted">{t[0]["html"]}</dt>'
                        f'<dd class="t-body">{t[1]["html"]}</dd></div>')
    excerpt = [t for t in texts(head) if t not in tx and t['style'] == 'body']
    excerpt = excerpt[-1]['html'] if excerpt else ''
    img = images(section(main, 'Post Image'))
    img_html = ''.join(f'<img src="{asset(i["src"])}" width="{i["w"]}" height="{i["h"]}" alt="" loading="lazy">'
                       for i in img)
    body = ''.join(f'<p class="t-body">{t["html"]}</p>'
                   for t in texts(section(main, 'Post Content')))

    aside = f'''<div class="post__aside">
          {eyebrow(tx[0])}
          <h1 class="t-h2">{tx[1]['html']}</h1>
          <dl class="post__meta">{''.join(meta)}</dl>
          <p class="t-sm muted">{excerpt}</p>'''

    if SIDKÄLLA in BREDA_INLÄGG:
        inner = f'''      <article class="post post--wide">
        <div class="post__top">
          {aside}
          </div>
          <div class="post__hero">{img_html}</div>
        </div>
        <div class="post__body">
          {body}
        </div>
      </article>'''
    else:
        inner = f'''      <article class="post">
        {aside}
          {img_html}
        </div>
        <div class="post__body">
          {body}
        </div>
      </article>'''
    return '\n'.join(x for x in [section_wrap(inner), related_posts(b)] if x)


def related_posts(b):
    latest = section(b, 'Latest Blog')
    if not latest:
        return ''
    title = texts(section(latest, 'Title'))
    cards = []
    for chunk in repeat_blocks(latest, 'Variant 1'):
        link = [l for l in walk(chunk) if l['type'] == 'link' and l.get('name') == 'Post Image'][0]
        img = images(link.get('children', []))[0]
        tx = texts(section(chunk, 'Post Content'))
        href = link['href']
        name = t(re.sub(r'</?a[^>]*>', '', tx[1]['html']))
        cards.append(f'''<article class="card">
          <a class="card__media" href="{href}"><img src="{asset(img["src"])}" alt="{esc(name)}" loading="lazy"></a>
          <div class="card__body">
            <p class="card__meta t-xs">{tx[0]['html']}</p>
            <h3 class="t-h6-sm"><a href="{href}">{name}</a></h3>
            <p class="card__excerpt t-xs">{tx[-1]['html']}</p>
          </div>
        </article>''')
    inner = f'''      <div class="page-head">
        <div class="page-head__title">
          {eyebrow(title[0])}
          <h2 class="t-h2">{title[1]['html']}</h2>
        </div>
      </div>
      <div class="cards">{''.join(cards)}</div>'''
    return section_wrap(inner)


def render_product(b):
    blocks = body(b)
    head = section(blocks, 'Page Title', 0)
    hero_img = images(head)
    tx = texts(head)
    hero = f'''      <div class="product__head">
        <div class="product__figure">
          {f'<img src="{asset(hero_img[0]["src"])}" width="{hero_img[0]["w"]}" height="{hero_img[0]["h"]}" alt="{esc(tx[0]["html"]) if tx else ""}">' if hero_img else ''}
        </div>
        <div class="product__intro">
          <h1 class="t-h3">{tx[0]['html'] if tx else ''}</h1>
          {''.join(f'<p class="t-sm">{t["html"]}</p>' for t in tx[1:])}
        </div>
      </div>'''

    sections = []
    seen_hero = False
    i = 0
    while i < len(blocks):
        if blocks[i]['type'] == 'begin' and blocks[i]['name'] == 'Page Title':
            depth, j = 1, i + 1
            while j < len(blocks) and depth:
                if blocks[j]['type'] == 'begin':
                    depth += 1
                elif blocks[j]['type'] == 'end':
                    depth -= 1
                j += 1
            if seen_hero:
                sections.append(blocks[i + 1:j - 1])
            seen_hero = True
            i = j
            continue
        i += 1

    parts = [section_wrap(hero)]
    for sec_blocks in sections:
        # Löptext samlas i .prose; tabellkomponenterna ligger centrerade för sig.
        groups, prose = [], []
        for blk in walk(sec_blocks):
            if blk['type'] == 'text':
                if blk['style'] == 'eyebrow' or (blk['style'] == 'body' and blk['html'].isupper()):
                    prose.append(eyebrow(blk))
                elif blk['tag'] in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
                    prose.append(f'<h2 class="t-h3">{blk["html"]}</h2>')
                elif blk['tag'] in ('ul', 'ol'):
                    prose.append(f'<{blk["tag"]} class="t-body rich">{blk["html"]}</{blk["tag"]}>')
                else:
                    prose.append(f'<p class="t-body rich">{blk["html"]}</p>')
            elif blk['type'] == 'image':
                prose.append(f'<img src="{asset(blk["src"])}" width="{blk["w"]}" height="{blk["h"]}" alt="" loading="lazy">')
            elif blk['type'] == 'video':
                if prose:
                    groups.append(f'<div class="prose">{"".join(prose)}</div>')
                    prose = []
                groups.append(video_html(blk))
            elif blk['type'] == 'embed':
                if prose:
                    groups.append(f'<div class="prose">{"".join(prose)}</div>')
                    prose = []
                groups.append(f'<div class="product__specs">{spec_html(blk["html"])}</div>')
        if prose:
            groups.append(f'<div class="prose">{"".join(prose)}</div>')
        parts.append(section_wrap('      ' + ''.join(groups), extra='section--prose', flush=True))
    parts.append(cta_html(b))
    return '\n'.join(p for p in parts if p)


# Produktsidorna. Namn och storlekar är lästa ur respektive sidas spec-tabell:
# tre av sidorna delar samma rubrik och ingress i Framer-originalet, så korten
# skiljs åt på det som faktiskt skiljer sidorna åt.
# HTP Roller 400. Till skillnad från de övriga produkterna kommer den inte ur
# Framer-exporten - text och specifikationer är hämtade ur produktbladet
# (NASPS_Spinner_ENG.pdf) och bilderna ur fotograferingen.
HTP_ROLLER = {
    'slug': 'product-htp-roller-400',
    'name': 'HTP Roller 400',
    'tagline': 'Excavator crab to handle and thread casings and rods',
    'lead': 'An attachment for handling drilled piles and drill rods, and for making threaded '
            'pile connections. Gripping and pipe rotation in one unit, operated through the '
            'excavator or by remote radio.',
    'image': 'assets/images/htp-roller-400.jpg',
    'wide': 'assets/images/htp-roller-400-wide.jpg',
    'gallery': [
        ('assets/images/htp-roller-400-front.jpg',
         'HTP Roller 400 seen from the front, with the roller assembly in the gripping section'),
        ('assets/images/htp-roller-400-grip.jpg',
         'HTP Roller 400 with the jaws closed around a casing'),
        ('assets/images/htp-roller-400-mount.jpg',
         'HTP Roller 400 from behind, with the excavator mounting bracket'),
    ],
    'body': [
        'HTP Roller 400 is an attachment, designed for installation on an excavator and '
        'intended for handling drilled piles, drill rods, and for making threaded pile '
        'connections. The attachment is equipped with both a standard gripping function and an '
        'additional pipe rotation function. Switching between these two operating modes is '
        'carried out using the remote control supplied with the unit. The primary operation is '
        'performed through the excavator’s hydraulic control system and rotator function.',
        'When making threaded connections on drilled piles, only one pile shall be handled at a '
        'time. It is recommended to grip the pile as close to the center point as possible in '
        'order to minimize unnecessary torsional forces and structural stress within the '
        'attachment. The maximum permissible load capacity of 2500 kg must not be exceeded '
        'during operation.',
        'During the threaded connection rotation process, the operation shall be carried out in '
        'a controlled and steady manner to avoid damage to the threads or connection surfaces. '
        'The connection is considered complete when the thread has been fully tightened or when '
        'friction grip between the contact surfaces ceases. All threaded connections shall '
        'subsequently be verified by visual inspection.',
        'The attachment may also be used for loading, lifting, and general handling of drill '
        'piles and similar materials. Caution shall be exercised during material handling due '
        'to the roller assembly integrated into the gripping section.',
        'The attachment must not be subjected to excessive external loads or unintended forces, '
        'for example during turning or repositioning of the excavator while carrying a load. '
        'Special attention and caution shall always be observed whenever personnel are present '
        'within the attachment’s hazard zone.',
    ],
    'specs': [
        ('Excavator size range', '15–25 tons (basic model)'),
        ('Grab weight', '650 kg'),
        ('Max casing size', '406 (508) mm'),
        ('Measurements', 'Width 1200 mm · height 1000 mm · depth 800 mm'),
        ('Jaw opening', '800 mm'),
        ('Torque', '5500 Nm @ 310 bar'),
        ('Max handling load', '2500 kg'),
        ('Operation', 'Excavator hydraulics or remote radio'),
        ('Patent', '# 20257133'),
    ],
}


def carousel(images, label='Product photos'):
    """Bildsnurra. Utan JS blir det en svepbar rad med scroll-snap; med JS
    tillkommer pilar, punkter och bildtext."""
    slides, dots = [], []
    for i, (src, alt) in enumerate(images):
        slides.append(
            f'<li class="carousel__slide" data-slide="{i}">'
            f'<img src="{asset(src)}" width="1050" height="1400" alt="{esc(t(alt))}"'
            f'{"" if i == 0 else " loading=\'lazy\'"}></li>')
        dots.append(
            f'<button class="slider-dot" type="button" data-goto="{i}" '
            f'aria-label="{t("Show image")} {i + 1} / {len(images)}"'
            f'{" aria-current=\'true\'" if i == 0 else ""}></button>')

    arrow = ('<svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M10 3.5 5.5 8l4.5 '
             '4.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" '
             'stroke-linejoin="round"/></svg>')
    return f'''<div class="carousel" data-carousel role="group" aria-roledescription="carousel"
           aria-label="{esc(label)}">
          <div class="carousel__viewport" tabindex="0">
            <ul class="carousel__track">{''.join(slides)}</ul>
          </div>
          <div class="carousel__controls">
            <button class="slider-arrow" type="button" data-prev aria-label="Previous image">
              {arrow}
            </button>
            <div class="slider-dots">{''.join(dots)}</div>
            <button class="slider-arrow slider-arrow--next" type="button" data-next
                    aria-label="Next image">{arrow}</button>
          </div>
          <p class="carousel__caption t-sm muted" data-caption aria-live="polite">{esc(t(images[0][1]))}</p>
        </div>'''


def render_htp_roller(_blocks=None):
    """Produktsida för HTP Roller 400 - innehållet kommer från produktbladet."""
    p = HTP_ROLLER
    hero = f'''      <div class="product__head">
        <div class="product__figure product__figure--photo">
          <img src="{asset(p['image'])}" width="1050" height="1400"
               alt="HTP Roller 400 attachment for excavators">
        </div>
        <div class="product__intro">
          {eyebrow(t(p['tagline']))}
          <h1 class="t-h3">{p['name']}</h1>
          <p class="t-body">{t(p['lead'])}</p>
          {btn('Request a quote', '/contact')}
        </div>
      </div>'''

    intro = ('<div class="prose">' + eyebrow('Introduction')
             + ''.join(f'<p class="t-body">{t(x)}</p>' for x in p['body']) + '</div>')

    rows = ''.join(f'<tr><th scope="row" class="t-sm">{t(k)}</th><td class="t-body">{t(v)}</td></tr>'
                   for k, v in p['specs'])
    specs = (f'<div class="prose"><h2 class="t-h3">{t('Technical data')}</h2></div>'
             f'<div class="product__specs"><table class="spec"><tbody>{rows}</tbody></table></div>')

    gallery = carousel(p['gallery'], f"{p['name']} photos")

    return '\n'.join([
        section_wrap(hero),
        section_wrap('      ' + intro, extra='section--prose', flush=True),
        section_wrap('      ' + specs, extra='section--prose', flush=True),
        section_wrap(f'      {gallery}', flush=True),
        cta_html(load('product-r-thread')),
    ])



# Dokumenten är dolda tills det är bestämt om de ska ligga publikt. Filerna
# ligger kvar i tools/dokument/, som inte publiceras - se undantagen i
# .github/workflows/pages.yml. Så här visar du dem igen: flytta tillbaka
# katalogen till assets/docs/ och sätt den här till True. Listan, texterna
# och översättningarna står kvar orörda så länge.
VISA_DOKUMENT = False

DAI_PRA = {
    'slug': 'product-dai-pra-injection-plants',
    'name': 'Dai Prà Mixing and Injection Plants',
    'tagline': 'Colloidal mixing, agitation and grout injection on one frame',
    'lead': 'Grouting plants from the Italian manufacturer Dai Prà — turbo mixer, agitator and '
            'injection pump assembled as one unit, from compact site units to fully automatic '
            'stations with datalogger. NASPS supplies, commissions and services them in the '
            'Nordics.',
    'image': 'assets/images/daipra-plant-frame.jpg',
    'image_size': (555, 740),
    'alt': 'Dai Prà plant with turbo mixer, agitator and injection pump in a lifting frame with roof',
    'gallery': [
        ('assets/images/daipra-plant-80.jpg',
         'DE/OL 80 plant with 300 l turbo mixer and 500 l agitator on a lifting frame'),
        ('assets/images/daipra-site.jpg',
         'Dai Prà plant in use on site, next to pallets of cement'),
        ('assets/images/daipra-panel.jpg',
         'Control panel with the datalogger display for pressure, volume and mix recipe'),
        ('assets/images/daipra-mixer.jpg',
         'Turbo mixer with its own motor and control cabinet'),
    ],
    'body': [
        'Dai Prà S.r.l. is an Italian manufacturer with roots in the early 20th century. The '
        'business started in tunnel and bridge construction and has over four generations '
        'specialised in machinery for geotechnical works. NASPS is the Nordic distributor and '
        'handles supply, commissioning, operator training and service.',
        'A plant is built from three parts. The turbo mixer produces a colloidal grout and '
        'handles cement or bentonite at ratios up to 2.5:1 cement to water without additives. '
        'The agitator holds the mixed grout and keeps it homogeneous by slow stirring until it '
        'is pumped. The injection pump delivers it at the set pressure and flow. For stable '
        'grout the agitator should hold at least twice the volume of the mixer.',
        'The plants are used for self-drilling anchors and micropiles, sheet pile and pipe wall '
        'sealing, tunnel grouting and post-grouting, jet grouting, soil stabilisation, shotcrete '
        'and geothermal work, and for injecting reagents in environmental remediation.',
        'Drive can be electric, diesel, hydraulic or compressed air. Electric plants suit sites '
        'with electrification requirements, and the compact units can also run straight off a '
        'drilling rig’s hydraulic system.',
        'Any electrically powered plant can be fitted with a datalogger. It records dosing, mix '
        'ratio and pumping parameters per work location, stops the injection automatically when '
        'a set pressure or volume is reached, and transfers data over USB or a SIM connection so '
        'parameters can be followed and adjusted from the office. Daily reports per location '
        'support documentation, traceability and billing.',
        'Every plant is configured for the project. Tell us the pressure, flow, number of '
        'injectors and level of automation you need — the data sheet below lists what we need to '
        'know — and we put together a proposal.',
    ],
    # Uppgifterna kommer ur Dai Pràs eget underlag, som inte är helt samstämmigt
    # mellan dokumenten. Sidan säger därför att siffrorna är riktvärden.
    'tables': [
        ('Injection pumps',
         ['Model', 'Max pressure', 'Max output'],
         [['DE/OL3', '70 bar', '30 l/min'],
          ['DE/OL 80', '85 bar', '60 l/min'],
          ['DE/OL 80S', '110 bar', '60 l/min'],
          ['DE/OL 100', '110 bar', '100 l/min'],
          ['DE/OL 130', '85 bar', '130 l/min'],
          ['DE/OL 130S', '85 bar', '215 l/min']]),
        ('Mixers and agitators',
         ['Unit', 'Tank volumes', 'Power source'],
         [['Turbo mixer', '150 · 300 · 500 · 1000 l',
           'Electric, diesel, hydraulic or compressed air'],
          ['Agitator', '300 · 500 · 750 · 1000 l',
           'Electric, diesel, hydraulic or compressed air']]),
        ('Compact units',
         ['Model', 'Flow rate', 'Max pressure'],
         [['Minimix 40', '0–60 l/min', '0–50 bar'],
          ['Minimix 50', '0–95 l/min', '0–120 bar']]),
        ('Packaged plants',
         ['Part', 'DE/OL 80 – T300 – AG500', 'DE/OL 100 – T300 – AG750'],
         [['Injection pump', '4 kW, 80 bar, 60 l/min', '9.2 kW, 110 bar, 100 l/min'],
          ['Turbo mixer', '300 l, 5.5 kW, 700 l/min', '300 l, 5.5 kW, 700 l/min'],
          ['Agitator', '500 l, 1.1 kW, 60 rpm', '750 l, 1.5 kW, 60 rpm'],
          ['Dimensions', '275 × 112 × h225 cm', '240 × 185 × h230 cm'],
          ['Weight', '950 kg', '1450 kg'],
          ['Power supply', '32 A', '32 A']]),
        ('Automation',
         ['Level', 'Display', 'Covers'],
         [['RemoteIn', '10&nbsp;inch',
           'Injection: break pressure, max pressure, volume, GIN stop and constant flow rate. '
           'Pressure sensor and flow meter included.'],
          ['RemoteMes', '10&nbsp;inch',
           'Mixing: three recipes weighed on load cells, compressor, pneumatic valves and water '
           'loading pump. Replaces the separate weighing system.'],
          ['RemoteTot', '16&nbsp;inch', 'Both of the above in one system.']]),
    ],
    'notes': [
        'Figures are indicative and confirmed for each configuration. Plants with automatic '
        'mixing (RemoteMes) or full automation (RemoteTot) need more room, roughly 200 × 200 cm, '
        'and the footprint is checked against the chosen setup.',
        'Accessories include wash pump with lance and hose reel, water loading pump, weighing '
        'system on load cells, compressor with pneumatic valves, hose reels, shotcrete nozzles '
        'and excavator attachments, packers, and silo and screw conveyor feeding.',
    ],
    'downloads': [
        ('assets/docs/daipra-data-request-form.pdf',
         'Data sheet for mixing and injection systems',
         'Fill in pressure, flow, number of injectors and level of automation, and send it to us.'),
        ('assets/docs/daipra-data-request-form.xlsx',
         'Data sheet, spreadsheet version',
         'The same form as a spreadsheet, if you would rather fill it in on screen.'),
        ('assets/docs/daipra-company-profile.pdf',
         'Dai Prà company profile',
         'The manufacturer’s own presentation, with areas of expertise and reference projects.'),
        ('assets/docs/daipra-environmental-remediation.pdf',
         'Environmental remediation technologies',
         'Dai Prà on injecting contaminated ground and regenerating drainage wells, in English '
         'and Swedish.'),
    ],
}

# Innehållet kommer ur MAITs två presentationer: DTH1220 (för webben) och
# MDT-seriens produktöversikt. Priserna i DTH1220-presentationen (avledarhuvud
# och spindeladapter) är utelämnade, liksom MDT 230B HP som ännu inte finns.
MAIT = {
    'slug': 'product-mait-dth1220',
    'name': 'MAIT Drill - DTH1220',
    'tagline': 'DTH piling rigs up to 1220 mm and the MDT micropiling range',
    'lead': 'Drilling rigs from the Italian manufacturer MAIT, building rigs since 1952. The '
            'DTH1220 is made for large-diameter DTH piling and interlocked casing walls up to '
            '1220 mm, and the MDT range covers micropiles, anchors, jet grouting, geothermal '
            'wells and tunnelling.',
    'image': 'assets/images/mait-dth1220-railway.jpg',
    'image_size': (1050, 1400),
    'alt': 'MAIT DTH1220 with the mast raised, drilling next to a railway line',
    'gallery': [
        ('assets/images/mait-dth1220-harbour.jpg',
         'DTH1220 with a large-diameter casing in the clamping device on a harbour site'),
        ('assets/images/mait-dth1220-casings.jpg',
         'Drilling an interlocked casing wall with 813 mm casings'),
        ('assets/images/mait-dth1220-railway.jpg',
         'DTH1220 working alongside a railway line'),
    ],
    'body': [
        'MAIT has built drilling rigs for construction since 1952. With the acquisition of MDT '
        'the range grew by 16 models for micropiling, anchoring, forepoling and well drilling, '
        'and MAIT has added a line of specialised rigs for DTH drilling from 273 to 1220 mm. '
        'NASPS supplies MAIT rigs in the Nordics.',
        'The DTH1220 is built for high-quality DTH piling at a high production rate. The mast '
        'moves 1 m sideways and 2 m vertically without changing the drilling angle, so piles '
        'are spotted quickly and accurately and casings can be cut at different heights. The '
        'mast can be pressed against the ground in every position, and the clamping device '
        'travels 1.2 m along the feed. For interlocked casing walls it holds and adjusts each '
        'casing, so no templates are needed.',
        'The rotary head tilts 93°, which lets rods and casings be added as full mast-length '
        'elements of up to 18 m. Fewer joints means less welding and more time drilling, and '
        'hexagonal joints can be locked in a horizontal position, which is safer.',
        'The mast inclines ±18.3° forward and back. Inclined bridge and harbour piles can then '
        'be drilled from the shore or from a lighter temporary trestle, often without a barge. '
        'The ±4° side inclination is made by tilting the whole rig, which keeps the winch rope '
        'in the right position on the drum and saves ropes.',
        'The extraction force runs from the main winch through a pulley system on top of the '
        'rotary head straight into the rotary shaft. The weight of the drill string and casing '
        'never loads the rotary gear, which gives the housing, bearings and gears a long life. '
        'A separate 14 t crowd winch adds feed force where it is needed, at the start of the '
        'hole and with large-diameter reverse circulation systems.',
        'Standard equipment includes a 4" air line with stepless flow control and a manifold '
        'for up to five compressors, a water pump, automatic greasing, wireless remote control '
        'of every function including tramming, four cameras, GPS and pile data recording, and '
        'remote service through CANLINK. The rig is folded into transport position in about an '
        'hour without removing pulleys or ropes.',
        'The MDT range runs from 5 to 85 tonnes, and nearly every model is radio controlled. '
        'Tell us the application, hole diameter, depth and site conditions, and we suggest the '
        'right rig.',
    ],
    'tables': [
        ('DTH1220 – drilling',
         ['Function', 'DTH1220'],
         [['Casing diameter', 'Up to 1220 mm'],
          ['Rotary head torque', '120 kNm, max 25 rpm'],
          ['Rotary stroke', '20.5 m'],
          ['Extraction force', '800 kN (4 × 200 kN)'],
          ['Pulldown force', '120 kN'],
          ['Main winch', '250 kN'],
          ['Service winch', '140 kN'],
          ['Mast inclination', '±18.3° forward and back, ±4° sideways'],
          ['Mast X–Y travel', '1.0 m horizontal, 2.0 m vertical'],
          ['Rotary head tilt', '93°'],
          ['Air line', '4", for up to five compressors']]),
        ('DTH1220 – base machine and transport',
         ['Part', 'DTH1220'],
         [['Engine', 'Caterpillar C9.3B ACERT, 280 kW (375 hp) at 2100 rpm'],
          ['Hydraulics', '5 pumps, 800 l oil tank'],
          ['Fuel tank', '430 l'],
          ['Crawler', 'Length 5900 mm, 900 mm shoes, track width 3000–4500 mm'],
          ['Counterweight', '14 t, removable'],
          ['Transport dimensions', 'Length 20.0 m, height 3.7 m'],
          ['Transport weight', 'About 79 t including counterweight']]),
        ('MDT multipurpose and jet grouting rigs',
         ['Model', 'Weight', 'Engine', 'Max torque', 'Feed stroke'],
         [['MDT 40K', '4.8 t', '55 kW', '14 kNm', '3.1 m'],
          ['MDT 40SK', '5.3 t + 3.6 t power pack', '115 kW', '14 kNm', '3.1 m'],
          ['MDT 60B', '7.6 t', '115 kW', '14 kNm', '3.5 m'],
          ['MP-M10', '11 t', '115 kW', '15 kNm', '3.65 m'],
          ['MDT 140B', '14.7 t', '129 kW', '32 kNm', '4 m'],
          ['MP-M16 DSP', '18–20 t', '129 kW', '32 kNm', '6 m'],
          ['MP-M16', '19 t', '160 kW', '32 kNm', '7.1 m'],
          ['MDT 230B', '23 t', '160 kW', '32 kNm', '10.5 m'],
          ['MDT 230K', '24.5 t', '160 kW', '32 kNm', '10.5 m']]),
        ('MDT vertical and geothermal rigs',
         ['Model', 'Weight', 'Engine', 'Max torque', 'Feed stroke'],
         [['MDT 80V', '11 t', '129 kW', '32 kNm', '3.4 m'],
          ['MDT 80VI', '11 t', '129 kW', '32 kNm', '3.4 m'],
          ['MDT 80VEG', '11.5 t', '129 kW', '32 kNm', '3 m'],
          ['MDT 200BEG', '20.4 t', '160 kW', '32 kNm', '3.81 m'],
          ['MDT 230V', '23 t', '209 kW', '32 kNm', '10.5 m'],
          ['MDT 300V', '36 t', '209 kW', '60 kNm', '16 m']]),
        ('MDT tunnelling rigs',
         ['Model', 'Weight', 'Engine', 'Max torque', 'Feed stroke'],
         [['MDT 140K', '32 t', '160 kW', '32 kNm', '13 m'],
          ['MDT 640GM', '85 t', '160 kW diesel or 132 kW electric', '32 kNm', '18–24 m']]),
    ],
    'notes': [
        'Figures are taken from MAIT’s own material and confirmed for each configuration. '
        'The 40K and 40SK are built for low headroom and confined or indoor spaces, the 230K '
        'has a central slew ring for sub-horizontal work in tunnels, the 80VEG and 200BEG are '
        'double-head rigs for geothermal drilling, and the 80VI and MP-M16 DSP are operated by '
        'hydraulic joystick instead of radio control.',
        'Options for the DTH1220 include a diverter head that collects the cuttings, a rotary '
        'spindle adapter made for your drill string connection, several clamping devices, and '
        'a cold weather package.',
    ],
}

# Innehållet kommer ur MAITs broschyr för MDT 230 B (V2, 04-2023). Bilderna är
# CAD-renderingarna ur samma broschyr, lagda på vita 3:4-ytor.
MAIT_230B = {
    'slug': 'product-mait-mdt230b',
    'name': 'MAIT Drill - MDT 230 B',
    'tagline': 'Multipurpose rig for micropiles, anchors and jet grouting',
    'lead': 'A 23-tonne multipurpose rig from MAIT’s MDT range, built for every drilling '
            'technique including jet grouting. The rotary head gives 32 kNm, and the mast '
            'reaches 30 m depth in a single stroke.',
    'image': 'assets/images/mait-mdt230b-rig.jpg',
    'image_size': (1050, 1400),
    'alt': 'MAIT MDT 230 B multipurpose drilling rig with the mast raised',
    'gallery': [
        ('assets/images/mait-mdt230b-rig.jpg',
         'MDT 230 B with the standard mast and working platform'),
        ('assets/images/mait-mdt230b-loader.jpg',
         'MDT 230 B with the CTAR hydraulic loader for casings and rods'),
        ('assets/images/mait-mdt230b-jet-grouting.jpg',
         'Jet grouting version with lattice mast extensions for 30 m single-pass depth'),
        ('assets/images/mait-mdt230b-horizontal.jpg',
         'MDT 230 B with the mast lowered for horizontal drilling'),
    ],
    'body': [
        'The MDT 230 B is the multipurpose rig in MAIT’s MDT range: a hydraulic crawler rig '
        'in the 23-tonne class for micropiles, anchors, DTH drilling, double-head drilling with '
        'casing and jet grouting. Like the DTH1220 it comes from MAIT in Italy, and NASPS '
        'supplies it in the Nordics.',
        'The standard mast gives a 6.7 m feed stroke. A 3.8 m mast extension takes it to '
        '10.5 m, and the jet grouting version with lattice extensions treats up to 30 m in a '
        'single pass, and with a rod carousel it reaches 52 m. The mast travels 1 m along '
        'its length, and feed and pullback force are both 100 kN.',
        'The standard rotary head gives 32 kNm through six gears, up to 132 rpm, with a '
        '114 mm free passage. It can be swapped for heads with a 140 mm passage, a 90 mm head, '
        'or a 700 rpm high-speed head, and a double-head set-up drills rods and casing at the '
        'same time.',
        'The GM440M clamp set holds 114 to 420 mm, or 90 to 300 mm with long jaw holders, and '
        'breaks joints with 93 kNm. Other clamp sets cover 48 to 610 mm, and a hydraulic '
        'casing extractor pulls 140 kN.',
        'Loaders save handling at the mast. The CTAR 6-7X3M takes 3 m casings from 133 to '
        '203 mm together with their rods, and automatic loaders are available for three rods, '
        'six 4.5 m rods, or 3 m rods with casing.',
        'The base machine runs on a 160 kW Volvo Penta engine, Stage V as standard and Stage '
        'IV final or Stage III where that is allowed. The crawler is 2.5 m wide with 600 mm '
        'pads and climbs 18°. In working order the rig weighs 23 to 26 tonnes depending on '
        'equipment.',
        'Tell us the application, hole diameter, depth and site conditions, and we suggest '
        'the right configuration.',
    ],
    'tables': [
        ('MDT 230 B – drilling',
         ['Function', 'MDT 230 B'],
         [['Rotary head torque', '32 kNm, 6 gears, max 132 rpm'],
          ['Rotary head passage', '114 mm, 4½" API stub shaft'],
          ['Feed stroke', '6.7 m standard, 10.5 m with mast extension'],
          ['Jet grouting depth', '30 m in one pass, 52 m with rod carousel'],
          ['Feed force', '100 kN'],
          ['Pullback force', '100 kN'],
          ['Mast translation', '1.0 m'],
          ['Clamp set GM440M', '114–420 mm, 325 kN clamping, 93 kNm breaking'],
          ['Hydraulic winch', '20 kN, 30 m cable']]),
        ('MDT 230 B – base machine and transport',
         ['Part', 'MDT 230 B'],
         [['Engine', 'Volvo Penta TAD 582 VE (Stage V), 160 kW (218 hp)'],
          ['Hydraulic oil tank', '620 l'],
          ['Fuel tank', '200 l'],
          ['Crawler', 'Length 3530 mm, 600 mm pads, width 2500 mm'],
          ['Travel speed', '1.5 km/h'],
          ['Max slope', '18° (32%)'],
          ['Transport length', '11.1 m'],
          ['Weight', '23–26 t depending on equipment']]),
        ('Rotary heads',
         ['Rotary head', 'Max torque', 'Max speed', 'Passage'],
         [['TR32000-114-4M (standard)', '32 kNm', '132 rpm', '114 mm'],
          ['TR32000-114-3M', '23 kNm', '114 rpm', '114 mm'],
          ['TR32000-114-2M', '15 kNm', '119 rpm', '114 mm'],
          ['TR32000-140-4M', '32 kNm', '132 rpm', '140 mm'],
          ['TR32000-140-3M', '22 kNm', '114 rpm', '140 mm'],
          ['TR32000-140-2M', '15 kNm', '119 rpm', '140 mm'],
          ['TR15000-90-2M', '15 kNm', '119 rpm', '90 mm'],
          ['TR10000-1M high speed', '10 kNm', '700 rpm', '2"']]),
        ('Clamp sets',
         ['Clamp set', 'Range', 'Clamping force', 'Breaking torque'],
         [['GM440M (standard)', '114–420 mm', '325 kN', '93 kNm'],
          ['GM240M', '48–230 mm', '238 kN', '39 kNm'],
          ['GM355M', '48–340 mm', '238 kN', '48 kNm'],
          ['GM580', '90–558 mm', '125 kN', '67 kNm'],
          ['GM650', '114–610 mm', '325 kN', '118 kNm']]),
    ],
    'notes': [
        'Figures are taken from MAIT’s own material and are nominal values at 100% '
        'efficiency. They are confirmed for each configuration.',
        'Options include the JGK230B jet grouting kit with timer and 60–140 mm hydraulic '
        'chuck, support feet, a sliding clamp trolley, water, foam and mud pumps, a line '
        'oiler, a particulate filter, rubber crawler pads, data recording, a hydraulic crane, '
        'extra rear counterweight and a cable control panel.',
    ],
}

DOWNLOAD_IKON = ('<svg viewBox="0 0 16 16" fill="none" aria-hidden="true">'
                 '<path d="M8 3v7.5M8 10.5 5 7.5M8 10.5l3-3M3.5 12.5h9" stroke="currentColor" '
                 'stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def filstorlek(rel):
    """Filens storlek i kB eller MB, till nedladdningslistan."""
    byte = os.path.getsize(os.path.join(ROOT, rel))
    return f'{byte / 1048576:.1f} MB' if byte >= 1048576 else f'{round(byte / 1024)} kB'


def downloads_html(filer):
    """Dokument att ladda ner. Varje rad anger filformat och storlek, så att
    besökaren vet vad som händer innan hen klickar."""
    rader = []
    for rel, titel, beskrivning in filer:
        typ = rel.rsplit('.', 1)[-1].upper()
        meta = typ + ' · ' + filstorlek(rel)
        rader.append(
            '<li class="download">'
            f'<a class="download__link" href="{asset(rel)}" download>'
            f'<span class="download__icon">{DOWNLOAD_IKON}</span>'
            '<span class="download__text">'
            f'<span class="download__title t-body">{t(titel)}</span>'
            f'<span class="download__desc t-sm muted">{t(beskrivning)}</span>'
            '</span>'
            f'<span class="download__meta t-xs">{meta}</span>'
            '</a></li>')
    intro = t('Everything here opens or downloads straight away. The data sheet is the quickest '
              'route to a proposal.')
    return ('<div class="prose">'
            f'<h2 class="t-h3">{t("Documents")}</h2>'
            f'<p class="t-body">{intro}</p></div>'
            f'<ul class="downloads">{"".join(rader)}</ul>')


def render_familj(p):
    """Produktsida för en produktfamilj: Dai Prà och MAIT.

    Skiljer sig från de övriga produktsidorna på två sätt: flera tabeller i
    stället för en enda specifikation, och (valfritt) en lista med dokument att
    ladda ner.
    """
    w, h = p['image_size']
    hero = (
        '      <div class="product__head">\n'
        '        <div class="product__figure product__figure--photo">\n'
        f'          <img src="{asset(p["image"])}" width="{w}" height="{h}" alt="{esc(t(p["alt"]))}">\n'
        '        </div>\n'
        '        <div class="product__intro">\n'
        f'          {eyebrow(t(p["tagline"]))}\n'
        f'          <h1 class="t-h3">{p["name"]}</h1>\n'
        f'          <p class="t-body">{t(p["lead"])}</p>\n'
        f'          {btn("Request a quote", "/contact")}\n'
        '        </div>\n'
        '      </div>')

    intro = ('<div class="prose">' + eyebrow(t('Introduction'))
             + ''.join(f'<p class="t-body">{t(x)}</p>' for x in p['body']) + '</div>')

    block = []
    for rubrik, huvud, rader in p['tables']:
        th = ''.join(f'<th scope="col" class="t-sm">{t(c)}</th>' for c in huvud)
        tr = ''
        for rad in rader:
            celler = ''.join(
                f'<th scope="row" class="t-sm">{t(c)}</th>' if i == 0
                else f'<td class="t-body">{t(c)}</td>' for i, c in enumerate(rad))
            tr += f'<tr>{celler}</tr>'
        block.append(
            f'<div class="prose"><h2 class="t-h5">{t(rubrik)}</h2></div>'
            '<div class="product__specs"><div class="table-scroll">'
            f'<table class="spec spec--cols"><thead><tr>{th}</tr></thead>'
            f'<tbody>{tr}</tbody></table>'
            '</div></div>')
    noter = ''.join(f'<p class="t-sm muted">{t(x)}</p>' for x in p['notes'])
    tabeller = (f'<div class="prose"><h2 class="t-h3">{t("Technical data")}</h2></div>'
                + '\n        '.join(block)
                + f'<div class="prose">{noter}</div>')

    delar = [
        section_wrap(hero),
        section_wrap('      ' + intro, extra='section--prose', flush=True),
        section_wrap('      ' + tabeller, extra='section--prose', flush=True),
    ]
    if VISA_DOKUMENT and p.get('downloads'):
        delar.append(section_wrap('      ' + downloads_html(p['downloads']),
                                  extra='section--prose', flush=True))
    delar.append(section_wrap('      ' + carousel(p['gallery'], p['name'] + ' photos'),
                              flush=True))
    delar.append(cta_html(load('product-r-thread')))
    return '\n'.join(delar)


def render_dai_pra(_blocks=None):
    return render_familj(DAI_PRA)


def render_mait(_blocks=None):
    return render_familj(MAIT)


def render_mait_230b(_blocks=None):
    return render_familj(MAIT_230B)


PRODUCTS = [
    {
        'slug': HTP_ROLLER['slug'],
        'name': HTP_ROLLER['name'],
        'sizes': 'Torque 5500 Nm · jaw 800 mm · 2500 kg',
        'desc': HTP_ROLLER['lead'],
        'img': HTP_ROLLER['image'],
        'photo': True,
        'render': 'htp',
    },
    {
        'slug': DAI_PRA['slug'],
        'name': DAI_PRA['name'],
        'sizes': '215 l/min · 120 bar · datalogger',
        'desc': DAI_PRA['lead'],
        'img': DAI_PRA['image'],
        'photo': True,
        'render': 'daipra',
    },
    {
        'slug': MAIT['slug'],
        'name': MAIT['name'],
        'sizes': 'DTH up to 1220 mm · 120 kNm · MDT range',
        'desc': MAIT['lead'],
        'img': MAIT['image'],
        'photo': True,
        'render': 'mait',
    },
    {
        'slug': MAIT_230B['slug'],
        'name': MAIT_230B['name'],
        'sizes': '32 kNm · 6.7–10.5 m stroke · 23 t',
        'desc': MAIT_230B['lead'],
        # Renderingen visas hel på plattan, som de andra renderade produkterna.
        'img': 'assets/images/mait-mdt230b-cutout.png',
        'render': 'mait230b',
    },
    {
        'slug': 'product-r-thread',
        'name': 'R Thread Self Drilling Anchor Bolt System',
        'sizes': 'R25 · R32 · R38 · R51',
        'desc': 'R thread self drilling anchor bolt system performs drilling, grouting &amp; '
                'anchoring in one step. Easy to process and no risks of drill hole collapse. '
                'Suitable for unstable conditions.',
    },
    {
        'slug': 'product-t-thread',
        'name': 'T Thread Self Drilling Anchor Bolt System',
        'sizes': 'T30 · T40 · T52 · T73 · T76 · T103 · T111 · T127 · T130 · T150 · T200',
        'desc': 'T thread self-drilling rock bolts, a wide range of diameter, and more powerful '
                'support. Widely used in complicated, loose, narrow spaces and broken '
                'geological conditions.',
    },
    {
        'slug': 'product-self-drilling-anchor-bolt',
        'name': 'Stainless Steel Self Drilling Anchor Bolt',
        'sizes': 'SXR25 · SXR32 · SXR38 · SXR51',
        'desc': 'Hollow anchor bars in stainless steel with couplers, hex nuts and plates — the '
                'SXR series, for ground conditions where corrosion resistance is decisive.',
    },
    {
        'slug': 'product-hot-dip',
        'name': 'Hot-dip Galvanizing Rock Bolts System',
        'sizes': 'ISO 1461 coating',
        'desc': 'Hot-dip galvanizing rock bolt is a sda rock bolt with good anti-corrosion '
                'property. It forms a protective layer by putting clean-surface products into '
                'molten galvanizing zinc.',
    },
    {
        # Duplex saknar egen produktsida - kortet visas utan Read more.
        'slug': None,
        'name': 'Duplex Coating Rock Bolt',
        'sizes': 'Hot-dip galvanizing + epoxy coating',
        'desc': 'Duplex coating rock bolt is a supporting method with better anti-corrosion '
                'effect, which combines hot-dip galvanizing method with epoxy coating method '
                'together, which hardens the surface and prevents coating from peeling off.',
        'img': 'assets/images/Nb9tZClpU1UVSJbUg21yXqFtNKU.png',
    },
]


def product_image(slug):
    """Produktbilden från sidans egen ingress."""
    img = images(section(body(load(slug)), 'Page Title', 0))
    return img[0] if img else None


def render_products():
    """Produktöversikten: stora kort som leder in till respektive produktsida."""
    cards = []
    for i, p in enumerate(PRODUCTS):
        href = '/' + p['slug'] if p['slug'] else None
        wide = ' product-card--wide' if i == len(PRODUCTS) - 1 and len(PRODUCTS) % 2 else ''
        photo = ' product-card__media--photo' if p.get('photo') else ''
        if p.get('img'):
            src, w, h = asset(p['img']), 1050, 1400
        else:
            img = product_image(p['slug'])
            src, w, h = (asset(img['src']), img['w'], img['h']) if img else (None, 0, 0)

        image = f'<img src="{src}" width="{w}" height="{h}" alt="" loading="lazy">'
        if href:
            media = (f'<a class="product-card__media{photo}" href="{href}" tabindex="-1" '
                     f'aria-hidden="true">{image}</a>')
            title = f'<a href="{href}">{p["name"]}</a>'
            action = btn('Read more', href)
        else:
            media = f'<div class="product-card__media{photo}">{image}</div>'
            title = p['name']
            action = ''
        cards.append(f'''<article class="product-card{wide}">
          {media if src else ''}
          <div class="product-card__body">
            <p class="product-card__sizes t-eyebrow">{t(p['sizes'])}</p>
            <h2 class="t-h5">{title}</h2>
            <p class="t-body">{t(p['desc'])}</p>
            {action}
          </div>
        </article>''')

    head_html = '      ' + page_head(
        t('Products'),
        t('Systems and components for demanding ground conditions'),
        [t('Self-drilling anchors, rock bolt systems, couplings and drilling tools — selected for '
           'structural performance, installation efficiency and site-proven durability. Every '
           'product page carries the full technical data.')])
    return section_wrap(head_html + f'''
      <div class="product-grid">{''.join(cards)}</div>''')


# --------------------------------------------------------------------------
# Sidregister
# --------------------------------------------------------------------------

# Produkter som har en egen renderare i stället för Framer-mallen.
EGNA_RENDERARE = {'htp': render_htp_roller, 'daipra': render_dai_pra,
                  'mait': render_mait, 'mait230b': render_mait_230b}

PAGES = [
    # (källa i tools/extracted, utfil, aktiv nav-post, renderare)
    ('index', 'index.html', '/', render_index),
    ('about', 'about.html', '/about', render_about),
    ('project', 'project.html', '/project', render_project),
    ('project__salen', 'project/salen.html', '/project', render_case),
    ('project__rodaulven', 'project/rodaulven.html', '/project', render_case),
    ('project__gronebacken', 'project/gronebacken.html', '/project', render_case),
    ('blog', 'blog.html', '/blog', render_blog),
    ('blog__epd-for-self-drilling-anchor-system',
     'blog/epd-for-self-drilling-anchor-system.html', '/blog', render_post),
    ('blog__self-drilling-anchor-bolt-technical-parameters',
     'blog/self-drilling-anchor-bolt-technical-parameters.html', '/blog', render_post),
    ('blog__project-salen', 'blog/project-salen.html', '/blog', render_post),
    ('blog__nasps-accelerates-growth', 'blog/nasps-accelerates-growth.html', '/blog', render_post),
    ('blog__röda-ulven-expands-in-skagshamn-–-investing-in-increased-capacity',
     'blog/röda-ulven-expands-in-skagshamn-–-investing-in-increased-capacity.html', '/blog', render_post),
    ('contact', 'contact.html', '', render_contact),
    ('faq', 'faq.html', '', render_faq),
    ('privacy', 'privacy.html', '', render_legal),
    ('terms', 'terms.html', '', render_legal),
    ('404', '404.html', '', render_404),
] + [(p['slug'], p['slug'] + '.html', '/products',
      EGNA_RENDERARE.get(p.get('render'), render_product))
     for p in PRODUCTS if p['slug']]


EXTRA_META = {
    # Sidor som inte finns i Framer-exporten och därför saknar metadata där.
    'product-htp-roller-400': {
        'title': 'HTP Roller 400 | NASPS - Nordic Anchor & Steel Pile Supply AB',
        'description': 'Excavator attachment for handling drilled piles and drill rods and for '
                       'making threaded pile connections. Torque 5500 Nm, jaw opening 800 mm, '
                       'max handling load 2500 kg.',
        'canonical': 'https://www.nasps.se/product-htp-roller-400',
        'og': 'assets/images/htp-roller-400.jpg',
    },
    'project__gronebacken': {
        # Projektsida skriven direkt i tools/extracted, utan Framer-förlaga.
        'title': 'Grönebacken, Gothenburg | NASPS - Nordic Anchor & Steel Pile Supply AB',
        'description': "T76/51 anchors as tie-back anchoring for 700 m² of dowelled sheet piling at "
                       "Botrygg's Grönebacken project in Kyrkbyn, Gothenburg, supplied to GrundX.",
        'canonical': 'https://www.nasps.se/project/gronebacken',
        'og': 'assets/images/gronebacken.jpg',
    },
    'blog__epd-for-self-drilling-anchor-system': {
        # Nyhetsinlägg skrivet direkt i tools/extracted, utan Framer-förlaga.
        'title': 'EPD registered for our self-drilling anchor system | NASPS - Nordic Anchor '
                 '& Steel Pile Supply AB',
        'description': 'The self-drilling anchoring system NASPS supplies has completed EPD '
                       'registration - life cycle based environmental data, documented for '
                       'procurement, environmental assessment and climate declarations.',
        'canonical': 'https://www.nasps.se/blog/epd-for-self-drilling-anchor-system',
        'og': 'assets/images/gronebacken-bars.jpg',
    },
    'blog__self-drilling-anchor-bolt-technical-parameters': {
        # Nyhetsinlägg skrivet direkt i tools/extracted, utan Framer-förlaga.
        'title': 'Technical parameters for self-drilling anchors | NASPS - Nordic Anchor '
                 '& Steel Pile Supply AB',
        'description': 'Diameter, wall thickness, load capacity, thread system and corrosion '
                       'protection - the technical parameters that decide which self-drilling '
                       'anchor suits a given project.',
        'canonical': 'https://www.nasps.se/blog/self-drilling-anchor-bolt-technical-parameters',
        'og': 'assets/images/gronebacken-couplings.jpg',
    },
    'product-dai-pra-injection-plants': {
        # Produktsida skriven direkt i tools/build.py, utan Framer-förlaga.
        'title': 'Dai Prà mixing and injection plants | NASPS - Nordic Anchor & Steel Pile '
                 'Supply AB',
        'description': 'Grouting plants from Dai Prà - turbo mixer, agitator and injection pump '
                       'on one frame, up to 215 l/min and 120 bar, with datalogger for pressure, '
                       'volume and mix recipe. Supplied and serviced by NASPS.',
        'canonical': 'https://www.nasps.se/product-dai-pra-injection-plants',
        'og': 'assets/images/daipra-plant-frame.jpg',
    },
    'product-mait-dth1220': {
        # Produktsida skriven direkt i tools/build.py, utan Framer-förlaga.
        'title': 'MAIT Drill - DTH1220 | NASPS - Nordic Anchor & Steel Pile Supply AB',
        'description': 'MAIT DTH1220 for DTH piling and interlocked casing walls up to 1220 mm, '
                       'with 120 kNm rotary head and ±18.3° mast inclination, and the MDT range '
                       'of micropiling, jet grouting, geothermal and tunnelling rigs.',
        'canonical': 'https://www.nasps.se/product-mait-dth1220',
        'og': 'assets/images/mait-dth1220-railway.jpg',
    },
    'product-mait-mdt230b': {
        # Produktsida skriven direkt i tools/build.py, utan Framer-förlaga.
        'title': 'MAIT Drill - MDT 230 B | NASPS - Nordic Anchor & Steel Pile Supply AB',
        'description': 'MAIT MDT 230 B multipurpose drilling rig for micropiles, anchors and jet '
                       'grouting, with 32 kNm rotary head, 100 kN feed force and up to 30 m '
                       'depth in a single stroke.',
        'canonical': 'https://www.nasps.se/product-mait-mdt230b',
        'og': 'assets/images/mait-mdt230b-rig.jpg',
    },
}


def meta_for(page):
    """Titel, beskrivning och canonical hämtas ur den ursprungliga exporten."""
    if page in EXTRA_META:
        return EXTRA_META[page]
    path = os.path.join(ROOT, 'pages', page + '.html')
    if not os.path.exists(path):
        return None
    src = open(path, encoding='utf-8').read()
    title = re.search(r'<title>(.*?)</title>', src, re.S)
    desc = re.search(r'<meta name="description" content="(.*?)"', src, re.S)
    canon = re.search(r'<link rel="canonical" href="(.*?)"', src)
    og = re.search(r'<meta property="og:image" content="https://framerusercontent.com/images/(.*?)"', src)
    return {
        'title': re.sub(r'\s*-\s*My Framer Site$', '',
                        (title.group(1) if title else 'NASPS')).replace('&amp;', '&'),
        'description': (desc.group(1) if desc else '').replace('&amp;', '&'),
        'canonical': canon.group(1) if canon else 'https://www.nasps.se/',
        'og': 'assets/images/' + og.group(1) if og else None,
    }


# Sidor som tagits bort men kan finnas indexerade eller länkade utifrån.
# GitHub Pages kan inte göra serveromdirigeringar, så de får en liten sida
# som skickar vidare. vercel.json ger en äkta 301 om sajten flyttar dit.
BORTTAGNA = {'product-shank_adapter': 'products'}


def redirect_page(gammal, ny, depth=0):
    """Vidarebefordran för en borttagen sida.

    GitHub Pages kan inte göra serveromdirigeringar, så sidan skickar vidare
    med meta refresh och pekar ut målet som canonical. Adresserna skrivs
    rotrelativt och görs sidrelativa av samma pipeline som övriga sidor.
    """
    # Måladressen relativt den här sidan. Meta refresh ligger i ett
    # content-attribut och nås inte av länkomskrivningen, så den räknas ut här.
    mål = ('../' * depth) + LANG['prefix'] + ny
    html = f'''<!doctype html>
<html lang="{LANG['html_lang']}">
<head>
  <meta charset="utf-8">
  <title>{t('This product is no longer part of our range.')} | NASPS</title>
  <link rel="canonical" href="{SITE}{LANG['prefix']}{ny}">
  <meta name="robots" content="noindex">
  <meta http-equiv="refresh" content="0; url={mål}">
  <link rel="stylesheet" href="/styles.css?v={version('styles.css')}">
</head>
<body>
  <main class="section">
    <div class="section__inner">
      <p class="t-body">{t('This product is no longer part of our range.')}
        <a class="rich" href="{mål}">{t('Go to our products')}</a>.</p>
    </div>
  </main>
</body>
</html>
'''
    return relative_urls(språkprefix(html), depth)


def bygg_språk(språk):
    """Bygger alla sidor för ett språk. Engelska i roten, svenska under sv/."""
    global LANG, ORDLISTA, SIDKÄLLA
    LANG = språk
    ORDLISTA = läs_ordlista(språk['kod'])
    prefix = språk['prefix']
    skrivna = []

    for source, out, current, render in PAGES:
        SIDKÄLLA = source
        blocks = []
        if os.path.exists(os.path.join(SRC, source + '.json')):
            blocks = översätt_block(load(source))
        m = meta_for(source) or {'title': 'NASPS', 'description': '',
                                 'canonical': SITE, 'og': None}
        ut = prefix + out
        sida = out[:-5]                      # about.html -> about
        sida = '' if sida == 'index' else sida
        base = '/' + out.rsplit('/', 1)[0] + '/' if '/' in out else '/'
        html = document(t(m['title']), t(m['description']), m['canonical'], render(blocks),
                        current, m['og'], base, footer=source != '404',
                        depth=ut.count('/'), sida=sida)
        skriv(ut, html)
        skrivna.append(ut)

    ut = prefix + 'products.html'
    html = document(t('Products | NASPS - Nordic Anchor & Steel Pile Supply AB'),
                    t('Self-drilling anchors, rock bolt systems and drilling tools from NASPS.'),
                    SITE + 'products', render_products(), '/products',
                    depth=ut.count('/'), sida='products')
    skriv(ut, html)
    skrivna.append(ut)

    for gammal, ny in BORTTAGNA.items():
        ut = prefix + gammal + '.html'
        skriv(ut, redirect_page(gammal, ny, ut.count('/')))
        skrivna.append(ut)

    return skrivna


def skriv(rel, html):
    path = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(html)


def skriv_sitemap(adresser):
    """Sitemap för båda språken, med hreflang-par så sökmotorer kopplar ihop dem."""
    rader = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"',
             '        xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for sida in adresser:
        for sp in SPRÅK:
            rader.append(f'<url><loc>{SITE}{sp["prefix"]}{sida}</loc>')
            for alt in SPRÅK:
                rader.append(f'  <xhtml:link rel="alternate" hreflang="{alt["html_lang"]}" '
                             f'href="{SITE}{alt["prefix"]}{sida}"/>')
            rader.append('</url>')
    rader.append('</urlset>')
    with open(os.path.join(ROOT, 'sitemap.xml'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(rader) + '\n')
    return len(adresser) * len(SPRÅK)


def main():
    alla = []
    for språk in SPRÅK:
        SAKNADE.clear()
        skrivna = bygg_språk(språk)
        alla += skrivna
        saknas = f', {len(SAKNADE)} strängar utan översättning' if SAKNADE else ''
        print(f'  {språk["kod"]}: {len(skrivna)} sidor{saknas}')

    if '--saknade' in sys.argv:
        LANG_SV = next(sp for sp in SPRÅK if sp['kod'] == 'sv')
        globals()['LANG'] = LANG_SV
        globals()['ORDLISTA'] = läs_ordlista('sv')
        SAKNADE.clear()
        bygg_språk(LANG_SV)
        mål = os.path.join(ROOT, 'tools', 'translations', 'sv.saknade.json')
        os.makedirs(os.path.dirname(mål), exist_ok=True)
        with open(mål, 'w', encoding='utf-8') as fh:
            json.dump({k: '' for k in sorted(SAKNADE)}, fh, indent=1, ensure_ascii=False)
        print(f'{len(SAKNADE)} strängar utan översättning -> {mål}')

    # 404 och vidarebefordringar hör inte hemma i en sitemap
    adresser = [out[:-5] for _, out, _, _ in PAGES if out != '404.html']
    adresser = ['' if a == 'index' else a for a in adresser] + ['products']
    n = skriv_sitemap(adresser)
    print(f'{len(alla)} sidor byggda, {n} adresser i sitemap.xml')


def url(href):
    return href.replace('./', '/')


if __name__ == '__main__':
    main()
