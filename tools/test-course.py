"""Exercise the full course in Chromium with packaged files and no network."""
from argparse import ArgumentParser
from contextlib import nullcontext
import json
import mimetypes
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
from urllib.parse import unquote, urlsplit
import zipfile

from playwright.sync_api import sync_playwright

from course_data import DATA, ROOT, HAN, read, edition

parser = ArgumentParser(description=__doc__)
source = parser.add_mutually_exclusive_group()
source.add_argument('--apk', type=Path, help='Use a built APK and the Android adapter')
source.add_argument('--offline', type=Path, help='Use the standalone Dazibao-Bao.html file')
source.add_argument('--internal', type=Path, default=ROOT/'.cache/internal',
                    help='Use a prepared directory and the Android adapter')
parser.add_argument('--screens', type=Path, help='Save the phone and desktop checks as PNGs')
parser.add_argument('--all-cards', action='store_true', help='Open and advance through every card in the UI')
parser.add_argument('--file-url', action='store_true', help='Open --offline directly from disk when local files are allowed')
args = parser.parse_args()
if args.file_url and not args.offline:
    parser.error('--file-url requires --offline')
START = 'https://lesson.invalid/'
DOCUMENT = args.offline.resolve().as_uri() if args.file_url else START+'Dazibao-Bao.html'
READ = 'dazibao.course.reading.v1'
PRACTICE = 'dazibao.course.practice.v1'
fixture = read(ROOT/'quotes/quotes.json')
source_chapters = edition()['chapters']
ordered = [q for c in source_chapters for q in c['quotes']]
errors = []
actions = []


def verify_data(lesson, audio, formats):
    course = read(lesson/'course.json')
    cards = course['cards']
    strokes = {**read(lesson/'characters.json'), **course['extra']}
    daily = read(lesson/'lessons.json')
    examples = {}
    passages = [q for c in course['chapters'] for q in c['quotes']]
    assert len(course['chapters']) == 33 and len(passages) == 427
    raw = {q['id']: q for c in read(DATA/'quotations.json')['chapters'] for q in c['quotes']}
    # Check lost words independently of the compiler and its correction table.
    english = {q['id']: q['en'] for q in passages}
    assert english['c04q14']['text'].startswith('In ordinary circumstances, contradictions among')
    assert 'no army opposed to the people' in english['c08q09']['text']
    assert english['c11q02']['text'].startswith('The masses are the real heroes')
    assert 'September 8, 1944' in english['c27q11']['source']
    expected = {}
    for q, original in zip(passages, ordered, strict=True):
        assert {k: v for k, v in q.items() if k != 'variants'} == original
        assert q['zh']['text'] == raw[q['id']]['zh']['text']
        assert not q['en']['text'][0].islower()
        assert 'Selected Works, Vol.' not in q['en']['text']
        assert q['en']['source'].endswith(('.', '*'))
        chars = HAN.findall(q['zh']['text'])
        for pos, ch in enumerate(chars):
            expected[ch] = True
            r = cards[ch][q['variants'].get(str(pos), 0)]
            examples[(q['id'], pos)] = (ch, r['py'])
    assert len(examples) == 50924 and len(expected) == 1597
    for qid, line in daily.items():
        for pos, tile in enumerate(line):
            ch = tile['ch']
            expected[ch] = True
            examples[(qid, pos)] = (ch, tile['solo'])
    assert len(expected) == 1604 and list(expected) == list(cards)
    assert set(strokes) == set(cards)
    clips = set()
    for ch, readings in cards.items():
        info = strokes[ch]
        data = read(lesson/'strokes'/(ch+'.json'))
        assert info['radical'] and info['count'] == len(data['medians']) == len(data['strokes']) > 0, ch
        assert all(data['strokes']) and all(data['medians']), ch
        assert readings and len({r['py'] for r in readings}) == len(readings), ch
        for r in readings:
            assert r['meaning'].strip() and r['py'] and examples[tuple(r['example'])] == (ch, r['py']), ch
            clips.add(r['audio'])
    for clip in clips:
        for ext in formats:
            assert len((audio/(clip+'.'+ext)).read_bytes()) > 1024, clip
    print(len(cards), 'cards,', sum(map(len, cards.values())), 'readings with examples,',
          len(clips), 'distinct character recordings in', ', '.join(formats), flush=True)
    return course


def serve(route):
    if args.offline and route.request.url == DOCUMENT:
        if args.file_url:
            route.continue_()
            return
        route.fulfill(body=args.offline.read_text(encoding='utf-8'), content_type='text/html; charset=utf-8')
        return
    url = urlsplit(route.request.url)
    name = unquote(url.path.lstrip('/'))
    if (url.scheme == 'https' and url.netloc == 'lesson.invalid' and
            '..' not in PurePosixPath(name).parts and '\\' not in name):
        if not args.offline:
            if name.startswith('action/'):
                actions.append(name)
                route.fulfill(status=204)
                return
            file = (audio if name.startswith('audio/') else web)/name
            if (name.startswith(('lesson/', 'audio/')) or name == 'ui.js') and file.is_file():
                route.fulfill(body=file.read_bytes(), content_type=mimetypes.guess_type(name)[0])
                return
    errors.append(route.request.url[:180])
    route.abort()


def start(lang='en'):
    page.goto(DOCUMENT if args.offline else START+'lesson/lesson.html', timeout=150000)
    if not args.offline:
        page.evaluate('state=>showLesson(state)', dict(
            offset=-1, date='2026-12-14', quote=fixture['quotes'][6], hasBook=True,
            hasCourse=True, languages=['zh', 'en'], lang=lang))
    page.locator('.tiles').wait_for()
    page.evaluate('document.fonts.ready')


def storage(key):
    return page.evaluate('key=>JSON.parse(localStorage.getItem(key))', key)


def tap(selector):
    page.locator(selector).first.tap()


def layout():
    assert page.evaluate("""() => {
      const t=document.querySelector('#today')
      return t.scrollWidth<=t.clientWidth+1 && document.body.scrollWidth<=innerWidth+1
    }"""), page.evaluate("document.querySelector('.sheet').dataset.view")


def screenshot(name):
    layout()
    if not args.screens:
        return
    # Let the WebView's transient tap highlight clear before taking a still.
    page.mouse.move(0, 0)
    page.wait_for_timeout(250)
    page.evaluate(r"""async() => {
      const style=getComputedStyle(document.querySelector('.bao'),'::before')
      for (const [,url] of style.backgroundImage.matchAll(/url\("([^"]+)"\)/g)) {
          const image = new Image()
          image.src=url
          await image.decode()
      }
      await document.fonts.ready
      await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))
    }""")
    page.screenshot(path=args.screens/(name+'.png'))


def language(lang):
    if args.offline:
        tap(f'.lang[lang={lang}]')
    else:
        page.evaluate('state=>showLesson(state)', dict(
            offset=-1, date='2026-12-14', quote=fixture['quotes'][6], hasBook=True,
            hasCourse=True, languages=['zh', 'en'], lang=lang))
    page.locator(f'html[lang={lang}]').wait_for()


def course_walk():
    # Visit every page through the controls, including both directions at each
    # chapter boundary. The DOM check compares both texts, sources and readings.
    result = page.evaluate(r"""async chapters=>{
      const $=s=>document.querySelector(s)
      const all=s=>Array.from(document.querySelectorAll(s))
      const eq=(actual,expected,id)=>{
        if(actual!==expected)throw Error(id+' '+String(actual).slice(0,100)+' != '+String(expected).slice(0,100))
      }
      const turn=async (button,id)=>{
        $(button).click()
        for(let i=0;i<20 && !$('.passageText,.finished');i++)await Promise.resolve()
        if(id)eq($('.panel').dataset.passage,id,'turn')
      }
      let prior, boundaries=0, total=0, glyphs=0
      for(const c of chapters)for(const [i,q] of c.quotes.entries()){
        eq($('.panel').dataset.passage,q.id,'order')
        if(!i && prior){
          await turn('.prevPassage',prior)
          await turn('.nextPassage',q.id)
          boundaries++
        }
        eq($('.passageTitle h1').textContent,c.enTitle,q.id)
        eq($('.sourceZh').textContent,q.zh.source,q.id)
        eq($('.passageEnglish p').textContent,q.en.text,q.id)
        eq($('.passageEnglish small').textContent,q.en.source,q.id)
        const text=Array.from($('.passageText').childNodes,n=>
          n.nodeType===3?n.textContent:n.querySelector('b').textContent).join('')
        eq(text,q.zh.text,q.id)
        const buttons=all('.glyph')
        eq(buttons.length,q.zh.text.match(/\p{Unified_Ideograph}/gu).length,q.id)
        const pinyin=buttons.map(b=>b.querySelector('span').textContent).join(' ')
        eq(pinyin,q.readings,q.id)
        glyphs+=buttons.length
        eq($('#today').scrollWidth<=$('#today').clientWidth+1,true,q.id)
        eq($('.prevPassage').disabled,!total,q.id)
        if(q.id==='c33q16')eq($('.nextPassage').textContent.includes('Finish'),true,q.id)
        await turn('.nextPassage')
        prior=q.id; total++
      }
      return [total,boundaries,glyphs,$('.finished .chapterDetail').textContent]
    }""", walk_input)
    assert result == [427, 32, 50924, '427 / 427'], result
    assert storage(READ)['finished']
    assert storage(READ)['read'] == [q['id'] for q in ordered]
    assert page.locator('.finished .bao').get_attribute('data-pose') == 'complete'
    screenshot('book-complete')
    print('427 passages and 50,924 character buttons match. All 32 chapter boundaries passed both ways.', flush=True)



def check_chapters():
    today = page.locator('time').text_content()
    original = page.locator('.tiles').inner_text()
    screenshot('daily')
    tap('[data-mode=chapters]')
    page.locator('.readOn').wait_for()
    assert page.locator('.chapterRow').count() == 33
    page.locator('.courseSearch input').fill('33')
    assert page.locator('.chapterRow').count() == 1
    page.keyboard.press('Escape')
    assert page.locator('.chapterRow').count() == 33
    page.locator('.courseSearch input').blur()
    assert page.locator('.bao[data-outfit=schoolgirl]').count() == 5
    colour = "getComputedStyle(document.querySelector('.sheet')).getPropertyValue('--ink2')"
    assert page.evaluate(colour) == '#223858'
    screenshot('chapters-schoolgirl')
    tap('.courseHero .bao')
    tap('[data-outfit=may-68].baoOption')
    assert page.locator('.bao[data-outfit=may-68]').count() == 5
    assert page.evaluate(colour) == '#722d32'
    tap('.courseHero .bao')
    tap('[data-outfit=red-guard].baoOption')
    assert page.locator('.bao[data-outfit=red-guard]').count() == 5
    assert page.evaluate(colour) == '#164e35'
    screenshot('chapters-red-guard')
    language('zh')
    assert page.locator('.chapterTitle b').first.text_content() == source_chapters[0]['zhTitle']
    page.set_viewport_size(dict(width=320, height=568))
    screenshot('chapters-zh')
    language('en')
    page.locator('.courseSearch input').fill('为了保证我们的党')
    tap('.resultRow')
    assert page.locator('.panel').get_attribute('data-passage') == 'c29q01'
    tap('.readingTools .copy')
    page.locator('.readingTools .copy', has_text='Copied').wait_for()
    q = source_chapters[28]['quotes'][0]
    if args.offline:
        copied = page.evaluate('navigator.clipboard.readText()')
        assert copied == '\n'.join([q['zh']['text'], q['en']['text'], '— '+q['zh']['source'], '— '+q['en']['source']])
    else:
        assert actions[-1] == 'action/passage/c29q01'
    tap('.readingTools .plain')
    page.locator('.readingTools .plain').nth(1).tap()
    assert not page.locator('.passageEnglish').is_visible()
    layout()
    page.locator('.readingTools .plain').nth(1).tap()
    target = page.locator('.glyph').nth(260)
    target.scroll_into_view_if_needed()
    y = page.locator('#today').evaluate('t=>t.scrollTop')
    assert y > 500
    ch = target.locator('b').text_content()
    py = target.locator('span').text_content()
    target.tap()
    page.locator('.wide:enabled').wait_for()
    assert page.locator('.grid').get_attribute('aria-label') == ch
    assert page.locator('.reading').text_content() == py
    page.keyboard.press('Escape')
    assert page.locator('.panel').get_attribute('data-passage') == 'c29q01'
    assert page.locator('.glyph:focus').get_attribute('data-pos') == '260'
    assert abs(page.locator('#today').evaluate('t=>t.scrollTop')-y) <= 1
    page.keyboard.press('Escape')
    assert page.locator('.courseSearch input').input_value() == '为了保证我们的党'
    start()
    tap('[data-mode=chapters]')
    assert page.locator('.chapterRow[aria-current]').get_attribute('data-chapter') == '29'
    assert page.locator('.bao[data-outfit=red-guard]').count() == 5
    tap('.readOn')
    assert page.locator('.panel.pinyin').get_attribute('data-passage') == 'c29q01'
    assert abs(page.locator('#today').evaluate('t=>t.scrollTop')-y) <= 1
    page.keyboard.press('ArrowLeft')
    assert page.locator('.panel').get_attribute('data-passage').startswith('c28q')
    page.keyboard.press('ArrowRight')
    page.locator('[data-passage=c29q01]').wait_for()
    tap('.readingTools .plain')
    page.keyboard.press('Escape')
    tap('.chapterRow')
    assert page.locator('.prevPassage').is_disabled()
    page.keyboard.press('ArrowLeft')
    assert page.locator('.panel').get_attribute('data-passage') == 'c01q01'
    page.set_viewport_size(dict(width=390, height=844))
    screenshot('passage')
    tap('.readingTools .plain')
    screenshot('pinyin')
    tap('.readingTools .plain')
    # Finishing the last chapter alone must leave earlier passages unread.
    tap('.readingBar .back')
    earlier = storage(READ)['read']
    assert earlier == [source_chapters[27]['quotes'][-1]['id']]
    tap('.chapterRow[data-chapter="33"]')
    for i in range(1, 17):
        page.locator(f'[data-passage=c33q{i:02}]').wait_for()
        page.keyboard.press('ArrowRight')
    page.locator('.finished').wait_for()
    assert not storage(READ)['finished']
    assert storage(READ)['read'] == earlier + [q['id'] for q in source_chapters[-1]['quotes']]
    tap('.restart')
    page.locator('[data-passage=c01q01]').wait_for()
    # Reset only the test browser's reading history for a strict sequential pass.
    tap('[data-mode=daily]')
    page.evaluate('key=>localStorage.removeItem(key)', READ)
    start()
    tap('[data-mode=chapters]')
    tap('.readOn')
    page.set_viewport_size(dict(width=320, height=568))
    course_walk()
    tap('.finished .primary')
    assert page.locator('.chapterCount', has_text='✓').count() == 33
    tap('.readOn')
    assert page.locator('.panel').get_attribute('data-passage') == 'c01q01'
    tap('[data-mode=daily]')
    assert page.locator('time').text_content() == today
    assert page.locator('.tiles').inner_text() == original
    print('All three outfits, both languages, copy, search, scroll, restart and return to Daily passed.', flush=True)


def trace(points):
    grid = page.locator('.grid')
    grid.scroll_into_view_if_needed()
    box = grid.bounding_box()
    width = box['width']-4
    for i, (x, y) in enumerate(points):
        page.mouse.move(box['x']+2+width*(.08+.84*x/1024),
                        box['y']+2+width*(.08+.84*(900-y)/1024), steps=6)
        if i == 0:
            page.mouse.down()
    page.mouse.up()


def wait_card(ch):
    page.locator(f'.grid[aria-label="{ch}"]').wait_for()
    page.locator('.wide:enabled').wait_for()
    page.locator('.ink', has_text='Listen').wait_for()
    assert not page.locator('.message').inner_text(), ch
    assert page.locator('.example mark').text_content() == ch
    layout()


def check_practice():
    book = storage(READ)
    page.set_viewport_size(dict(width=390, height=844))
    tap('[data-mode=characters]')
    assert page.locator('.entry').count() == 40
    assert page.locator('.review').is_disabled()
    tap('.courseHero .bao')
    tap('.baoOption[data-outfit=schoolgirl]')
    screenshot('characters')
    search = page.locator('.courseSearch input')
    for query in ('lǐng', 'ling', 'collar'):
        search.fill(query)
        assert page.locator('[data-char=领]').count() == 1
    search.fill('')
    assert page.locator('.pageBar .arrow').first.is_disabled()
    # Check every index page independently of the continuous practice queue.
    listed = page.evaluate("""() => {
        const chars=[]
        for(let i=0;i<41;i++){
          chars.push(...Array.from(document.querySelectorAll('.entry'),e=>e.dataset.char))
          document.querySelector('.pageBar .arrow:last-child').click()
        }
        return chars
    }""")
    assert listed == list(course['cards'])
    assert page.locator('.pageBar .arrow').last.is_disabled()
    tap('.pageBar .arrow')
    assert page.locator('.entry').count() == 40
    tap('[data-mode=characters]')
    tap('.startPractice')
    wait_card('领')
    page.locator('.steps path').nth(10).wait_for()
    screenshot('practice')
    page.set_viewport_size(dict(width=760, height=660))
    assert page.locator('.colophon').evaluate('e=>e.getBoundingClientRect().bottom<=innerHeight+1')
    screenshot('practice-desktop')
    page.set_viewport_size(dict(width=390, height=844))
    tap('.example')
    assert page.locator('.sampleChinese').text_content() == ordered[0]['zh']['text']
    assert page.locator('.sampleBox .passageEnglish p').text_content() == ordered[0]['en']['text']
    assert page.locator('.sampleBox mark').text_content() == '领'
    screenshot('example')
    page.keyboard.press('Escape')
    page.locator('.sampleBox').wait_for(state='detached')
    assert storage(READ) == book
    tap('.skip')
    wait_card('导')
    assert storage(PRACTICE)['done'] == []
    tap('.again')
    wait_card('我')
    assert storage(PRACTICE)['weak'] == ['导']
    tap('.known')
    wait_card('们')
    assert storage(PRACTICE)['done'] == ['我']
    start()
    tap('[data-mode=characters]')
    tap('.startPractice')
    wait_card('们')
    page.keyboard.press('Escape')
    page.locator('.courseSearch input').fill('得')
    tap('[data-char=得]')
    page.set_viewport_size(dict(width=320, height=568))
    wait_card('得')
    assert page.locator('.pronunciation').all_text_contents() == ['dé', 'děi', 'de']
    for i, r in enumerate(course['cards']['得']):
        page.locator('.pronunciation').nth(i).tap()
        wait_card('得')
        assert page.locator('.reading').text_content() == r['py']
        assert page.locator('.meaning').text_content() == r['meaning']
    language('zh')
    page.locator('.grid[aria-label=得]').wait_for()
    assert page.locator('.reading').text_content() == 'de'
    layout()
    language('en')
    page.set_viewport_size(dict(width=390, height=844))
    tap('.back')
    page.locator('.courseSearch input').fill('一')
    tap('[data-char=一]')
    wait_card('一')
    tap('.wide')
    trace([(800, 700), (140, 80)])
    page.locator('.bao[data-pose=retry]').wait_for()
    assert storage(PRACTICE)['weak'] == ['导', '一']
    trace(read(web/'lesson/strokes/一.json')['medians'][0])
    page.locator('.bao[data-pose=complete]').wait_for()
    assert storage(PRACTICE)['done'] == ['我', '一']
    tap('.known')
    tap('.back')
    tap('.review')
    wait_card('导')
    tap('.known')
    wait_card('一')
    tap('.wide')
    trace(read(web/'lesson/strokes/一.json')['medians'][0])
    page.locator('.bao[data-pose=complete]').wait_for()
    tap('.known')
    page.locator('.finished').wait_for()
    assert storage(PRACTICE)['weak'] == []
    assert len(storage(PRACTICE)['done']) == 3
    tap('.finished .primary')
    tap('.reset')
    page.keyboard.press('Escape')
    assert page.locator('.confirmation').is_hidden()
    assert len(storage(PRACTICE)['done']) == 3
    tap('.reset')
    tap('.confirmReset')
    assert page.locator('.reset').is_disabled()
    assert storage(PRACTICE) is None and storage(READ) == book
    assert page.locator('.bao').get_attribute('data-outfit') == 'schoolgirl'
    page.locator('.courseSearch input').fill('星')
    tap('[data-char=星]')
    wait_card('星')
    tap('.example')
    assert page.locator('.sampleChinese').text_content() == fixture['quotes'][0]['zh']
    assert page.locator('.sampleBox .passageEnglish p').text_content() == fixture['quotes'][0]['tr']['en']
    tap('.sampleBox .x')
    page.locator('.sampleBox').wait_for(state='detached')
    tap('.back')
    tap('.reset')
    tap('.confirmReset')
    assert storage(PRACTICE) is None and storage(READ) == book
    page.set_viewport_size(dict(width=760, height=660))
    tap('[data-mode=chapters]')
    screenshot('desktop')
    print('Skip, review, reset, restart, three readings of 得, wrong stroke, retry and completion passed.', flush=True)



def check_every_card():
    page.set_viewport_size(dict(width=390, height=844))
    tap('[data-mode=characters]')
    tap('.startPractice')
    # Wait for the real stroke file and the writing buttons every time.
    # Advancing early cancels playback, just as a quick press would.
    for ch, readings in course['cards'].items():
        result = page.evaluate("""async ch => {
          const $=s=>document.querySelector(s)
          const deadline=performance.now()+8000
          while(!$('.wide:enabled') || $('.grid').getAttribute('aria-label')!==ch) {
            if(performance.now()>deadline)throw Error('Missing card '+ch)
            await new Promise(resolve=>setTimeout(resolve,5))
          }
          const summary=[$('.reading').textContent,$('.meaning').textContent,
              $('.example mark').textContent,$('.facts b').textContent,
              Number($('.facts div:last-child b').textContent),$('.message').textContent]
          $('.known').click()
          return summary
        }""", ch)
        info = metadata[ch]
        assert result == [readings[0]['py'], readings[0]['meaning'], ch, info['radical'], info['count'], ''], result
    page.locator('.finished').wait_for()
    assert storage(PRACTICE)['done'] == list(course['cards'])
    assert page.locator('.finished .chapterDetail').text_content() == '1,604 / 1,604'
    screenshot('set-complete')
    print('Opened all 1,604 cards with writing controls, then reached the end of the set.', flush=True)


def check_storage():
    page.add_init_script("""Object.defineProperty(window,'localStorage',{
      get(){throw new DOMException('Denied','SecurityError')}
    })""")
    start()
    tap('[data-mode=characters]')
    assert page.locator('.saveNote').inner_text() == read(ROOT/'quotes/ui.json')['en']['storageOff']
    tap('.startPractice')
    tap('.known')
    tap('.back')
    assert page.locator('progress').get_attribute('value') == '1'
    print('With storage blocked, progress survives navigation within the session.', flush=True)


if args.apk:
    subprocess.run([sys.executable, ROOT/'tools/check-apk.py', args.apk], check=True)

package = zipfile.ZipFile(args.apk, metadata_encoding='utf-8') if args.apk else nullcontext()
with package as apk, sync_playwright() as pw:
    web = zipfile.Path(apk, 'assets/') if apk else args.internal/'web'
    audio = web if apk else args.internal
    course = verify_data(web/'lesson', audio/'audio', ('m4a',) if apk else ('m4a', 'opus'))
    metadata = {**read(web/'lesson/characters.json'), **course['extra']}
    walk_input = []
    for c in course['chapters']:
        quotes = []
        for q in c['quotes']:
            readings = ' '.join(course['cards'][ch][q['variants'].get(str(j), 0)]['py']
                                for j, ch in enumerate(HAN.findall(q['zh']['text'])))
            quotes.append(dict(q, readings=readings))
        walk_input.append(dict(c, quotes=quotes))
    browser = pw.chromium.launch(executable_path=shutil.which('google-chrome') or shutil.which('chromium'))
    page = browser.new_page(viewport=dict(width=390, height=844), reduced_motion='reduce',
                            locale='en-US', has_touch=True, is_mobile=True,
                            permissions=['clipboard-read', 'clipboard-write'])
    page.set_default_timeout(12000)
    page.context.set_offline(True)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda m: errors.append(m.text[:160]) if m.type == 'error' else None)
    page.route('**/*', serve)
    start()
    check_chapters()
    check_practice()
    if args.all_cards:
        check_every_card()
    check_storage()
    assert not errors, errors[:4]
    browser.close()
    print('Offline Chromium checks passed for', args.apk or args.offline or args.internal)
