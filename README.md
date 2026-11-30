# nasps.se

Statisk sajt i NASPS designspråk. Sidorna är handskriven HTML mot ett gemensamt
designsystem i [`styles.css`](styles.css) — inget ramverk, ingen runtime utöver
[`script.js`](script.js) (mobilmeny, FAQ-dragspel, storlekstabbar, bildsnurra,
videofasad, parallax på bildbanden).

Designen är hämtad ur den tidigare Framer-sajten: färger, typografi, mått,
sektionsindelning och all text kommer därifrån. Originalexporten ligger kvar i
[`pages/`](pages/) som referens.

## Språk

Sajten byggs på två språk. Engelska ligger på rotadressen, svenska under `/sv/`
med samma slugs: `/about` och `/sv/about`. Språkväxlaren i sidhuvudet länkar
till samma sida i det andra språket, och varje sida har `hreflang` för båda.

All text går genom `t()` i `tools/build.py` och slås upp i
`tools/translations/sv.json`, nycklad på den engelska källsträngen. Saknas en
översättning används originalet — en ofullständig ordlista ger alltså engelsk
text, inte en trasig sida. Lista det som saknas med:

```sh
python3 tools/build.py --saknade    # -> tools/translations/sv.saknade.json
```

Följande står kvar på engelska med avsikt: **produktnamn**, spec-tabellernas
innehåll (teknisk data från leverantören), och Framers mall-badge som ändå inte
renderas. `tools/translations/en.json` används tvärtom för rättelser i
källtexten — Röda Ulven-sidan är skriven på svenska i Framer-exporten och får
sin engelska text därifrån.

## Struktur

| Rutt | Fil |
|---|---|
| `/` | `index.html` |
| `/about` | `about.html` |
| `/sv/…` | svensk version av varje sida |
| `/project` | `project.html` |
| `/project/salen`, `/project/rodaulven`, `/project/gronebacken` | `project/*.html` |
| `/products` | `products.html` — produktöversikt med kort |
| 8 produktsidor | `product-*.html` |

Produktöversikten listar nio produkter: Duplex Coating Rock Bolt saknar egen sida
och visas som ett kort utan Read more-länk (`'slug': None` i `PRODUCTS`). Shank
Adapter är borttagen och `/product-shank_adapter` omdirigeras till `/products`.
| `/blog` + 5 inlägg | `blog.html`, `blog/*.html` |
| `/contact`, `/faq`, `/privacy`, `/terms`, `/404` | resp. fil |

Huvudmenyn är Home / About us / Products / Project / News + kontaktknappen.

Alla interna adresser är **relativa till sidan** (`about`, `../about`,
`./` för start). Det gör att sajten fungerar oavsett var den ligger: på
domänroten via Vercel, eller i en underkatalog som GitHub Pages
(`danielmiari.github.io/nasps/`). Mallarna skriver `/about` internt —
omskrivningen sker på ett ställe, i `relative_urls()` i `tools/build.py`.

Adresserna är utan filändelse, vilket kräver en värd som mappar `/about` →
`about.html`. GitHub Pages och Vercel gör det, liksom `tools/serve.py`.

## Publicering

Sajten ligger på GitHub Pages, tills vidare på
`danielmiari.github.io/nasps/`.

**Byta till egen domän:** lägg först in DNS-posterna hos GoDaddy (fyra A-poster
på apex mot 185.199.108–111.153, och `www` som CNAME mot `danielmiari.github.io.`).
Kopiera sedan `tools/CNAME.väntar` till `CNAME` i rotkatalogen och pusha.
Ordningen spelar roll: läggs CNAME in före DNS börjar GitHub genast omdirigera
förhandsadressen till domänen, som då fortfarande pekar någon annanstans.

Filen ska redigeras i repot, inte via GitHubs gränssnitt — gränssnittet
committar en egen version och då hamnar repot ur synk.

`.github/workflows/pages.yml` kör `tools/build.py` och `tools/check_links.py`
vid varje push till `main` och publicerar resultatet. Bygget behöver bara
Pythons standardbibliotek. Att sidorna ändå är incheckade gör repot
publicerbart även om workflowen skulle fallera.

`vercel.json` ligger kvar för den dag sajten flyttar till Vercel — Pages läser
den inte. Sidor som tagits bort listas i `BORTTAGNA` i `tools/build.py` och får
en liten vidarebefordringssida, eftersom Pages inte kan göra serveromdirigeringar.

## Förhandsvisa lokalt

```sh
python3 tools/serve.py        # http://127.0.0.1:8000
python3 tools/check_links.py  # löser varje intern länk mot sin egen sida
```

`python3 -m http.server` duger **inte** — den hittar inte `about.html` när
webbläsaren ber om `/about` utan svarar med sin egen felsida. `tools/serve.py`
gör samma sak som Vercel: provar `about.html`, `about/index.html`, och visar
sajtens egen `404.html` för okända adresser. Är porten upptagen tas nästa
lediga och adressen skrivs ut.

## Designtokens

Typsnitt: **Plus Jakarta Sans** (självhostad i `assets/fonts/`, variabel vikt).

| Roll | Hex |
|---|---|
| Text / mörk bas | `#1e1e1c` |
| Bakgrund | `#f1efea` |
| Vit | `#ffffff` |
| Accent röd | `#ee3423` |
| Accent orange (hover) | `#e8792f` |

Typografiskalan (`.t-display` 64 → `.t-xs` 12) och stegen mellan brytpunkterna
följer originalets. Brytpunkter: desktop ≥1200px, tablet 810–1199px, telefon
<810px. Sidbredd max 1440px, sektionspadding 50/40px.

## Bygga om sidorna

Sidorna genereras ur innehållet i `tools/extracted/` så att sidhuvud, sidfot och
komponenter hålls identiska på alla sidor:

```sh
python3 tools/extract.py pages/*.html   # innehåll ur Framer-exporten -> JSON
python3 tools/build.py                  # JSON + mallar -> HTML i roten
```

Grönebacken-projektet har ingen Framer-förlaga: `tools/extracted/project__gronebacken.json`
och kortet i `project.json` är skrivna för hand i samma blockstruktur, med engelsk källtext
och svenska i `sv.json`. Metadata ligger i `EXTRA_META`. Nya projekt läggs till på samma sätt.

Blogginlägg utan Framer-förlaga läggs till på samma sätt: en fil i `tools/extracted/`, ett
kort i `blog.json`, en rad i `PAGES` och metadata i `EXTRA_META`. Inlägg som listas i
`BREDA_INLÄGG` får en bredare uppställning — bilden bredvid ingressen och brödtexten under
båda — i stället för standardmallens två spalter, som lämnar högerspalten tom när texten
är kort.

HTP Roller 400 finns inte i Framer-exporten — dess text, specifikationer och
bilder ligger i `HTP_ROLLER` överst bland produkterna i `tools/build.py`. Nya
produkter läggs till på samma sätt: en post i `PRODUCTS` (kortet och sidan) och
en i `SHOWCASE` (startsidans karusell).

Dai Prà-sidan ligger i `DAI_PRA` och har en egen renderare, eftersom den till
skillnad från övriga produktsidor har flera tabeller i stället för en enda
specifikation, och en lista med dokument att ladda ner. Vilken renderare en
produkt får styrs av `EGNA_RENDERARE`; utan nyckeln `render` används
Framer-mallen.

MAIT-sidan (`MAIT`) är byggd på samma sätt och delar renderaren
`render_familj()` med Dai Prà: DTH1220 med två tabeller och MDT-serien i tre
tabeller efter användning. Innehållet kommer ur MAITs presentationer för DTH1220
och MDT-serien. Priserna i DTH1220-presentationen är utelämnade, liksom MDT 230B
HP, som ännu inte är lanserad. Bilderna är beskurna till 3:4 ur fotona av
DTH1220 vid järnvägen, i hamnen och vid en sammanlåst rörvägg.

MDT 230 B (`MAIT_230B`) har en egen sida med samma renderare. Innehållet kommer
ur MAITs broschyr för MDT 230 B (V2, 04-2023), och bilderna är broschyrens
CAD-renderingar, lagda på vita 3:4-ytor.

Dokumentlistan på Dai Prà-sidan är **avstängd** med `VISA_DOKUMENT = False`, i
väntan på besked om dokumenten ska ligga publikt. Filerna ligger kvar i
`tools/dokument/`, som inte publiceras — `tools/` är undantaget i
`.github/workflows/pages.yml`. Så här tas listan i bruk igen: flytta katalogen
till `assets/docs/` och sätt flaggan till `True`. Listan, texterna och
översättningarna står kvar orörda så länge. `downloads_html()` läser
filstorleken från disk, så listan behöver inte uppdateras när en fil byts ut.

Måtten i Dai Pràs eget underlag är inte helt samstämmiga — företagspresentationen,
den engelska produktpresentationen och prislistan anger delvis olika tryck och
flöden. Tabellerna följer den engelska produktpresentationen, och sidan säger att
siffrorna är riktvärden som bekräftas per konfiguration.

`extract.py` behövs bara om innehållet i `pages/` ändras. Redigera du HTML-filerna
direkt skrivs ändringarna över nästa gång `build.py` körs — layoutändringar hör
hemma i `tools/build.py`, formgivning i `styles.css`.

`styles.css` och `script.js` länkas med ett innehållshash (`?v=…`) som byts vid
varje bygge. Det hindrar webbläsare från att para ihop ny HTML med gammal
cachad CSS eller JS — en blandning som ger trasig layout utan att något syns
fel i källkoden.

## Bildverktyg

Produktrenderingarna ligger på genomskinlig bakgrund. Kommer en ny bild med
vit platta bakom sig:

```sh
python3 tools/cutout.py bild.png bild.png
```

Den plockar bort den vita ytan och den mjuka slagskuggan, mjukar upp kanten och
sparar som palett-PNG i samma storleksordning som de övriga bilderna.

## Övrigt

- `assets/images/` — bilder, `assets/fonts/` — typsnitt
- `content/`, `assets-all.txt`, `list-*.txt`, `urls.txt` — underlag från exporten
- Produktsidornas spec-tabeller är egna HTML-komponenter från exporten. Data
  för storleksflikarna ritas av embed-koden i webbläsaren och fanns därför inte
  i exporten — den hämtas i stället med `python3 tools/scrape_specs.py` från
  nasps.se och sparas i `tools/extracted/specs.json`.
