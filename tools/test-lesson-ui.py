"""Use Chromium to test the shared lesson from the source files or a built APK."""
from argparse import ArgumentParser
from contextlib import nullcontext
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit
import json
import mimetypes
import shutil
import statistics
import zipfile
from playwright.sync_api import sync_playwright

parser = ArgumentParser(description=__doc__)
source = parser.add_mutually_exclusive_group()
source.add_argument('--apk', type=Path, help='Read all lesson files and audio from this APK')
source.add_argument('--internal', type=Path, help='Test the directory made by prepare-internal.py')
parser.add_argument('--all-audio', action='store_true', help='Play each line in all four modes and each character reading')
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
errors = []


def local(route):
    url = urlsplit(route.request.url)
    path = unquote(url.path.removeprefix('/'))
    if (url.scheme != 'https' or url.netloc != 'lesson.invalid' or
            '..' in PurePosixPath(path).parts or '\\' in path or
            not (path.startswith(('audio/', 'lesson/')) or path == 'ui.js')):
        errors.append(route.request.url)
        route.abort()
        return
    file = (audio_root if path.startswith('audio/') else src)/path
    if not file.is_file():
        errors.append(path)
        route.abort()
        return
    route.fulfill(body=file.read_bytes(), content_type=mimetypes.guess_type(path)[0])


package = zipfile.ZipFile(args.apk, metadata_encoding='utf-8') if args.apk else nullcontext()
with package as apk, sync_playwright() as pw:
    src = zipfile.Path(apk, 'assets/') if apk else args.internal/'web' if args.internal else root/'desktop/src'
    audio_root = src if apk else args.internal or root
    quote_file = src/'quotes.json' if apk else root/'quotes/quotes.json'
    quotes = json.loads(quote_file.read_text(encoding='utf-8'))
    browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
    page = browser.new_page(viewport={'width':360,'height':740}, reduced_motion='reduce',
                            has_touch=bool(apk), is_mobile=bool(apk))
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.route('**/*', local)
    page.goto('https://lesson.invalid/lesson/lesson.html')

    has_book = not apk or 'assets/book.json' in apk.namelist()
    has_course = (src/'lesson/course.json').is_file()

    def show(index,lang='en'):
        # Match the three quotation fields passed by QuoteActivity.renderToday.
        q = {key: quotes['quotes'][index][key] for key in ('id', 'tr', 'source')}
        page.evaluate('state=>showLesson(state)', dict(offset=0,date='2026-12-12',lang=lang,hasBook=has_book,
                                                       hasCourse=has_course,languages=quotes['languages'],quote=q))
        assert page.locator('.tiles').inner_text().strip()
        assert page.locator('.bookBtn').count() == int(has_book)
        assert page.evaluate('document.body.scrollWidth <= innerWidth'), (q['id'],lang)

    def check_position(*, fit=False):
        # One mascot, aligned with the right edge of the lesson, above the footer.
        assert page.locator('.bao').count() == 1
        assert page.evaluate("""fit => {
            const box = s => document.querySelector(s).getBoundingClientRect()
            const b = box('.lessonEnd .bao'), controls = box('.actions')
            const footer = box('.colophon')
            const lesson = document.querySelector('#today')
            return lesson.scrollWidth <= lesson.clientWidth + 1 &&
                (!fit || footer.bottom <= innerHeight + 1) &&
                b.left + b.width / 2 > footer.left + .65 * footer.width &&
                b.right <= footer.right + 1 && Math.abs(footer.top - b.bottom) < 1 &&
                b.width >= Math.min(120, innerWidth * .28) &&
                (b.left >= controls.right - 1 || b.top >= controls.bottom - 1)
        }""", fit)

    def draw(points):
        grid = page.locator('.grid')
        grid.scroll_into_view_if_needed()
        box = grid.bounding_box()
        # Map the source medians to the square inside the border and writer padding.
        side = box['width'] - 4
        scale = .84 * side / 1024
        left, top = box['x'] + 2 + .08 * side, box['y'] + 2 + .08 * side
        for i, (x, y) in enumerate(points):
            page.mouse.move(left + x * scale, top + (900 - y) * scale, steps=6)
            if not i:
                page.mouse.down()
        page.mouse.up()

    assert quotes['languages'] == ['zh','en']
    assert len(quotes['quotes']) == 25
    # The first visit must respect reduced motion. A second visit should not
    # trigger another entrance when the user changes the date or language.
    page.set_viewport_size(dict(width=360, height=613))
    show(6)
    check_position(fit=True)
    assert page.locator('.lessonEnd .arrive').evaluate(
        "e=>getComputedStyle(e,'::before').animationName==='none'")
    assert page.evaluate("getComputedStyle(document.querySelector('.press')).colorScheme.includes('only')")
    page.set_viewport_size(dict(width=320, height=568))
    show(6)
    check_position(fit=True)
    assert not page.locator('.arrive').count()
    assert len(set(page.locator('.tile').evaluate_all('tiles => tiles.map(t=>t.offsetTop)'))) == 2
    for w,h in [(360,740),(760,660)]:
        page.set_viewport_size(dict(width=w,height=h))
        for i,q in enumerate(quotes['quotes']):
            for lang in quotes['languages']:
                show(i,lang)
                try:
                    check_position(fit=True)
                except AssertionError as exc:
                    raise AssertionError((q['id'], lang, w, h)) from exc
                if q['id'] == 'q07':
                    # Preserve the parallel clauses, including on a phone.
                    rows = page.locator('.tile').evaluate_all(
                        'tiles => tiles.map(t=>t.offsetTop)')
                    assert len(set(rows[:6])) == len(set(rows[6:])) == 1
                    assert rows[0] < rows[6]
    for lang in quotes['languages']:
        show(5,lang)
        check_position()
        assert page.locator('.lang').all_text_contents() == ['zh','en']
        assert page.locator('.lang[aria-pressed=true]').text_content() == lang
        assert page.locator('.translation p').count() == int(lang == 'en')
        # This notice has to travel with the app even when there is no network.
        page.locator('.colophon > button').last.click()
        label = '仅限非商业使用' if lang == 'zh' else 'Non-commercial use only'
        page.locator('.credits summary', has_text=label).click()
        page.locator('.credits pre', has_text='Yining 苡柠').wait_for()
        assert '2024.05.15' in page.locator('.credits pre').inner_text()
        if not has_book:
            policy = '隐私政策' if lang == 'zh' else 'Privacy policy'
            page.locator('.credits summary', has_text=policy).click()
            page.locator('.credits pre', has_text='Privacy policy').wait_for()
        page.locator('.back').click()
        page.wait_for_selector('.tile')
    # Preview all 24 illustrations without navigating or changing a lesson.
    poses = json.loads((src/'lesson/bao/wardrobe.json').read_text(encoding='utf-8'))['poses']
    assert len(poses) == 12
    for w, h in [(320,568),(360,740),(760,660)]:
        page.set_viewport_size(dict(width=w,height=h))
        show(5)
        check_position()
        bao = page.locator('.bao')
        assert bao.get_attribute('data-outfit') == 'schoolgirl'
        assert bao.get_attribute('data-pose') == 'welcome'
        bao.click()
        assert page.locator('.baoOption').all_text_contents()[:2] == ['✓  Schoolgirl', 'Red Guard']
        assert page.evaluate('''async () => {
            for (const option of document.querySelectorAll('.baoOption')) {
                const img = new Image()
                img.src = getComputedStyle(option,'::before').backgroundImage.slice(5,-2)
                await img.decode()
                if(img.naturalWidth!==2048 || img.naturalHeight!==1536) return false
            }
            const picker=document.querySelector('.baoPicker')
            return picker.scrollWidth<=picker.clientWidth && picker.scrollHeight<=picker.clientHeight+1
        }''')
        seen = set()
        for pose in poses:
            assert page.locator('.baoOption').evaluate_all(
                '(opts, id)=>opts.every(o=>o.dataset.pose===id)',pose['id'])
            seen.add(page.locator('.baoOption').first.evaluate(
                "o=>getComputedStyle(o,'::before').backgroundPosition"))
            page.keyboard.press('ArrowRight')
        assert len(seen) == 12
        assert page.locator('.baoOption').first.get_attribute('data-pose') == 'welcome'
        page.keyboard.press('Escape')
        assert not page.locator('dialog').count()
        assert bao.evaluate("e=>e===document.activeElement")
        page.locator('.outfits').click()
        page.locator('.baoOption[data-outfit="red-guard"]').click()
        page.reload()
        show(5,'zh')
        assert bao.get_attribute('data-outfit') == 'red-guard'
        bao.click()
        assert page.locator('.baoOption[aria-pressed=true]').inner_text().endswith('红卫兵')
        assert page.evaluate('Lesson.back()')
        assert not page.locator('dialog').count()
        show(5)
        tile = page.locator('.tile').first
        with page.expect_response('**/audio/*.m4a') as response:
            if apk:
                tile.tap()
            else:
                tile.click()
        assert response.value.ok
        assert bao.get_attribute('data-outfit') == 'red-guard'
        assert bao.bounding_box()['width'] >= 125
        page.wait_for_selector('.steps path')
        page.locator('.ink', has_text='Listen').wait_for()
        assert bao.get_attribute('data-pose') == 'teach'
        assert not page.locator('.message').inner_text()
        page.locator('.wide').click()
        page.wait_for_selector('.writing')
        assert bao.get_attribute('data-pose') == 'write'
        bao.click()
        page.locator('.baoOption[data-outfit="schoolgirl"]').click()
        assert bao.get_attribute('data-pose') == 'write'
        assert bao.get_attribute('data-outfit') == 'schoolgirl'
        assert page.locator('.writing').count() == 1
        page.locator('.back').click()
        page.wait_for_selector('.tile')
        assert page.locator('.tile').first.evaluate('t=>t===document.activeElement')
    # One missed stroke, then a completed 一. Use the same writer after a resize.
    stroke = json.loads((src/'lesson/strokes/一.json').read_text(encoding='utf-8'))['medians'][0]
    for w,h in [(760,660),(360,740)]:
        page.set_viewport_size(dict(width=w,height=h))
        show(3)
        page.locator('.tile').first.click()
        page.locator('.wide').click()
        draw([(540,800),(530,500),(530,100)])
        page.locator('.score',has_text='Mistakes 1').wait_for()
        page.wait_for_selector('.bao[data-pose=retry]')
        draw(stroke)
        page.locator('.score',has_text='Complete').wait_for()
        assert page.locator('.score').inner_text().endswith('Mistakes 1')
        assert page.locator('.bao[data-pose=complete]').count() == 1
        page.locator('.outline').click()
        page.wait_for_selector('.bao[data-pose=teach]')
        page.locator('.back').click()
        check_position()
    # Observe the media clock and tile changes. The Audio element is off screen.
    timings = json.loads((src/'lesson/times.json').read_text(encoding='utf-8'))
    lessons = json.loads((src/'lesson/lessons.json').read_text(encoding='utf-8'))
    page.evaluate("""() => {
        const play = HTMLMediaElement.prototype.play
        window.finished = 0
        HTMLMediaElement.prototype.play = function (...args) {
            window.lessonAudio = this
            this.addEventListener('ended', () => window.finished++, {once:true})
            return play.apply(this, args)
        }
    }""")
    played = set()
    delays = []
    for index in range(len(quotes['quotes'])) if args.all_audio else [2]:
        show(index)
        key = quotes['quotes'][index]['id']
        cues = timings[key]['cues']
        page.evaluate("""() => {
            const tiles = Array.from(document.querySelectorAll('.tile'))
            new MutationObserver(changes => {
                for (const {target} of changes) {
                    if (target.classList.contains('lit')) {
                        window.highlights.push([tiles.indexOf(target), window.lessonAudio.currentTime])
                    }
                }
            }).observe(document.querySelector('.tiles'), {
                attributes:true, attributeFilter:['class'], subtree:true
            })
        }""")
        for slow,chorus in [(False,False),(True,False),(False,True),(True,True)]:
            page.evaluate('window.highlights = []')
            page.locator('.choice input').nth(0).set_checked(slow)
            page.locator('.choice input').nth(1).set_checked(chorus)
            sound_id = 'g'+key if chorus else key
            before = page.evaluate('window.finished')
            with page.expect_response('**/audio/'+sound_id+'.m4a') as response:
                page.locator('.line').click()
            assert response.value.ok
            page.wait_for_selector('.tile.lit', timeout=4000)
            pose = 'class' if chorus else 'slow' if slow else 'read'
            page.wait_for_selector(f'.lessonEnd .bao[data-pose={pose}]')
            assert page.evaluate('window.lessonAudio.preservesPitch')
            assert page.evaluate('window.lessonAudio.playbackRate') == (.7 if slow else 1)
            page.locator('.line',has_text='Play').wait_for()
            assert page.evaluate('window.finished') == before + 1, sound_id
            observed = page.evaluate('window.highlights')
            assert [i for i, t in observed] == list(range(len(cues))), (sound_id, slow, observed)
            for i, t in observed:
                a, b, _ = cues[i]
                assert a - .03 <= t <= b + .03, (sound_id, i, t, a, b)
                delays.append(1000 * (t - a))
            assert not page.locator('.tile.lit').count()
            assert page.locator('.lessonEnd .bao[data-pose=smile]').count() == 1
            assert not page.locator('.message').inner_text()
        if args.all_audio:
            for i, t in enumerate(lessons[key]):
                sound_id = t['audio']
                if sound_id in played:
                    continue
                before = page.evaluate('window.finished')
                with page.expect_response('**/audio/'+sound_id+'.m4a') as response:
                    page.locator('.tile').nth(i).click()
                assert response.value.ok
                page.wait_for_selector('.steps path')
                page.locator('.ink', has_text='Listen').wait_for()
                assert page.evaluate('window.finished') == before + 1, sound_id
                assert page.locator('.reading').inner_text() == t['solo']
                assert not page.locator('.message').inner_text()
                played.add(sound_id)
                page.locator('.back').click()
                page.wait_for_selector('.tile')
            print(key, 'passed 4 modes,', len(played), 'character readings so far', flush=True)
    if args.all_audio:
        assert played == {t['audio'] for line in lessons.values() for t in line}
        assert len(delays) == 4 * sum(len(line) for line in lessons.values())
    print(len(delays), 'highlights in order. Delays from cue start in media time (ms)',
          'median', round(statistics.median(delays), 1),
          '95th percentile', round(statistics.quantiles(delays, n=20)[18], 1),
          'maximum', round(max(delays), 1))
    # Stop in the middle of a line, then interrupt the slow reading with
    # a character. A pending timer must never light an old tile again.
    show(2)
    page.locator('.line').click()
    page.wait_for_selector('.tile.lit')
    page.evaluate('window.oldTiles = Array.from(document.querySelectorAll(".tile"))')
    page.locator('.choice input').first.check()
    assert page.evaluate('window.lessonAudio.paused && !window.oldTiles.some(t => t.matches(".lit"))')
    page.locator('.line').click()
    page.wait_for_selector('.tile.lit')
    assert page.evaluate('window.lessonAudio.playbackRate') == .7
    page.locator('.tile').first.click()
    page.wait_for_selector('.steps path')
    page.locator('.ink', has_text='Listen').wait_for()
    assert page.evaluate('window.lessonAudio.paused && !window.oldTiles.some(t => t.matches(".lit"))')
    assert not page.locator('.message').inner_text()
    assert not errors, errors
    print('Chromium with', 'APK assets' if apk else 'local files',
          'passed 25 lessons, both languages, voice credits, Bao placement, reduced motion, writing, focus, character audio and timed highlights in 4 playback modes')
    browser.close()
