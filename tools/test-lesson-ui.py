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
    browser = pw.chromium.launch(executable_path=shutil.which('google-chrome') or shutil.which('chromium'))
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
    # English sound cues follow the heard tone. The written pinyin remains
    # available both as a preference and in the character's accessible name.
    show(2)
    assert page.get_by_role('button', name='Play the line').count() == 1
    assert page.locator('.tile .sound').all_text_contents() == ['way','run','meen','foo','woo']
    assert page.locator('.tile').nth(3).get_attribute('aria-label') == '服 fú, Say it foo, goes up'
    page.locator('.sayHelp').click()
    guide = page.get_by_role('dialog', name='How to say it')
    assert guide.is_visible() and '“oo” in “food”' in guide.inner_text()
    assert guide.locator('.sayTone').count() == 2
    assert guide.evaluate('e=>e.scrollWidth<=e.clientWidth')
    assert page.evaluate('Lesson.back()')
    assert not guide.count() and page.locator('.sayHelp').evaluate('e=>e===document.activeElement')
    page.locator('.sayToggle').click()
    assert page.locator('.tile').nth(3).get_attribute('aria-label') == '服 fú'
    page.reload()
    show(0)
    assert page.locator('.sayToggle[aria-pressed=false]').count() == 1
    assert page.locator('.tile .py').first.is_visible() and page.locator('.sandhi').is_visible()
    page.locator('.sayToggle').click()
    assert not page.locator('.sandhi').is_visible()
    page.locator('.sayHelp').click()
    assert 'Tone changes' in guide.text_content()
    page.keyboard.press('Escape')
    page.locator('.sayBox').wait_for(state='detached')
    show(2)
    page.locator('.tile').nth(3).click()
    assert page.get_by_role('img', name='foo, goes up').count() == 1
    page.locator('.sayHelp').click()
    assert page.evaluate('Lesson.back()') and page.locator('.study').is_visible()
    assert page.evaluate('Lesson.back()')
    page.locator('.tile').first.wait_for()
    show(2,'zh')
    assert not page.locator('.say,.sound,.sayHelp').count()
    # Denied persistent storage must still allow a session preference.
    page.evaluate("Object.defineProperty(window,'localStorage',{configurable:true,get(){throw new Error('blocked')}})")
    show(2)
    page.locator('.sayToggle').click()
    show(6)
    assert page.locator('.sayToggle[aria-pressed=false]').count() == 1
    page.reload()
    for w,h in [(360,740),(760,660)]:
        page.set_viewport_size(dict(width=w,height=h))
        for i,q in enumerate(quotes['quotes']):
            for lang in quotes['languages']:
                show(i,lang)
                try:
                    check_position(fit=True)
                except AssertionError as exc:
                    raise AssertionError((q['id'], lang, w, h)) from exc
                if lang == 'en':
                    assert page.locator('.tile .sound').evaluate_all('''nodes=>nodes.every(node=>{
                        const word=node.firstElementChild.getBoundingClientRect()
                        const tone=node.lastElementChild.getBoundingClientRect()
                        return word.width && tone.width && (word.right<=tone.left || tone.bottom<=word.top)
                    })'''), (q['id'],w)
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
        assert page.evaluate('''() => {
            const box=s=>document.querySelector(s).getBoundingClientRect()
            return box('.outfits .symbol').right <= box('.outfits').right &&
                   box('.outfits').right <= box('.info').left
        }''')
        # This notice has to travel with the app even when there is no network.
        page.locator('.colophon > button').last.click()
        assert not page.locator('.outfits').is_visible()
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
    # Preview all 36 outfit and pose combinations without navigating or changing a lesson.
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
        assert page.locator('.baoOption').all_text_contents() == ['✓  Schoolgirl', 'Red Guard', 'Bao Bao']
        assert page.evaluate(r'''async () => {
            for (const option of document.querySelectorAll('.baoOption')) {
                const style = getComputedStyle(option,'::before')
                const images = [...style.backgroundImage.matchAll(/url\("([^"]+)"\)/g)]
                if (images.length !== (option.dataset.outfit==='may-68' ? 2 : 1)) return false
                if (!style.filter.includes('drop-shadow')) return false
                for (const [,url] of images) {
                    const img = new Image()
                    img.src = url
                    await img.decode()
                    if(img.naturalWidth!==2048 || img.naturalHeight!==1536) return false
                }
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
    played_lines = set()
    delays = []
    for index in range(len(quotes['quotes'])) if args.all_audio else [2]:
        show(index)
        key = quotes['quotes'][index]['id']
        played_lines.add(key)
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
            pose = 'class' if chorus else 'read'
            page.wait_for_selector(f'.lessonEnd .bao[data-pose={pose}]')
            assert not page.locator('.baoVoice').count()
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
            assert page.locator('.lessonEnd .bao[data-pose=welcome]').count() == 1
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
    # Explicit playback only. A character, cancellation or replay never
    # adds a second credit. Also run once with reduced motion disabled.
    assert page.evaluate("JSON.parse(localStorage['dazibao.bao.lines']).length") == len(played_lines)
    page.evaluate("localStorage.clear()")
    page.reload()
    page.emulate_media(reduced_motion="no-preference")
    show(2)
    def record_mouth():
        # A short syllable can open and close between two Playwright polls.
        page.evaluate("""() => {
            const node=document.querySelector('.bao')
            window.framesSeen=[]
            window.watchMouth?.disconnect()
            window.watchMouth=new MutationObserver(()=>{
                if (node.dataset.mouth) framesSeen.push([node.dataset.mouth,
                    node.querySelector('.baoVoice .wave')?.getAttribute('transform'),
                    node.querySelector('.baoVoice .wave')?.style.display, node.dataset.pose])
            })
            window.watchMouth.observe(node,{attributes:true,attributeFilter:['data-mouth']})
        }""")

    record_mouth()
    page.locator('.line').click()
    page.locator('.baoVoice').wait_for()
    page.locator('.line').click()
    assert not page.locator('.baoVoice').count()
    assert not page.evaluate("localStorage.getItem('dazibao.bao.lines')")
    page.locator('.tile').first.click()
    page.locator('.bao[data-pose=speak] .baoVoice').wait_for()
    page.locator('.ink', has_text='Listen').wait_for()
    assert not page.locator('.baoVoice').count()
    assert not page.evaluate("localStorage.getItem('dazibao.bao.lines')")
    show(2)
    record_mouth()
    page.locator('.line').click()
    page.locator('.baoEarned').click()
    assert set(page.evaluate('framesSeen.map(f=>f[0])')) == {'open','closed','round'}
    assert page.locator('.baoPin:enabled').count() == 2
    page.locator('[data-clip=star]').click()
    assert page.locator('.baoOption .baoClip').count() == 3
    for extra in ('beret','shades'):
        page.locator(f'[data-accessory={extra}]').click()
    assert page.locator('.baoOption .baoExtras').count() == 3
    page.locator('.baoOption[data-outfit=may-68]').click()
    assert page.locator('.bao[data-outfit=may-68][data-beret] .baoExtras').count() == 1
    # Render the actual clothing sheet. A shifted sleeve can cover a paw
    # or a prop without changing any element's bounding box.
    covered = page.locator('.bao').evaluate(r"""async (node,poses)=>{
        const style=getComputedStyle(node,'::before')
        const layers=[...style.backgroundImage.matchAll(/url\("([^"]+)"\)/g)]
        if (layers.length!==2 || !style.filter.includes('drop-shadow') ||
            getComputedStyle(node,'::after').backgroundImage!=='none') return ['sticker layers']
        const [coat,base]=await Promise.all(layers.map(async ([,url])=>{
            const image=new Image()
            image.src=url
            await image.decode()
            return image
        }))
        const canvas = document.createElement('canvas')
        canvas.width = canvas.height = 512
        const ctx = canvas.getContext('2d',{willReadFrequently:true})
        const points = {
          welcome:[[120,255]], read:[[151,452],[310,452],[230,446]],
          slow:[[150,355],[196,369],[285,390],[327,410]],
          class:[[73,350],[435,370]], copy:[[103,345],[118,298]],
          speak:[[129,305]], teach:[[122,360],[60,262]],
          write:[[154,415],[157,375],[348,450],[210,458]],
          retry:[[244,345]], correct:[[91,375]],
          complete:[[108,288],[433,288]], smile:[[194,341]]
        }
        const problems=[]
        poses.forEach(({id},i)=>{
            const [rgba,original]=[coat,base].map(sheet=>{
                ctx.clearRect(0,0,512,512)
                ctx.drawImage(sheet,i%4*512,Math.floor(i/4)*512,512,512,0,0,512,512)
                return ctx.getImageData(0,0,512,512).data
            })
            const offset=(x,y)=>4*(512*y+x)
            const alpha=(x,y)=>rgba[offset(x,y)+3]
            // All hair above the eyes, then the face between the raised paws.
            if (rgba.subarray(0,4*512*284).some(v=>v)) problems.push(id+' hair')
            for(let y=284;y<=326;y++){
                if (rgba.subarray(offset(208,y),offset(317,y)).some(v=>v)) {
                    problems.push(id+' face')
                    break
                }
            }
            if (points[id].some(([x,y])=>alpha(x,y))) problems.push(id+' paw or prop')
            if (!alpha(282,360)) problems.push(id+' collar')
            // Find the cream chin in the original pose. Skip the mouth and raised paws.
            // Sample one pixel inside the jaw to allow for antialiasing at its edge.
            const face=(x,y)=>{
                const p=offset(x,y)
                return original[p]>210 && original[p+1]>180 && original[p+2]>165 && original[p+3]>220
            }
            let samples=0
            for(let x=192;x<=333;x++){
                if (!face(x,318)) continue
                let y=318
                while(y<352 && face(x,y)) y++
                samples++
                if (alpha(x,y-2)>128) { problems.push(id+' jaw at '+x); break }
            }
            if (!samples) problems.push(id+' missing face')
            // The original red scarf and navy dress must stay behind the new clothes.
            // Exclude the red book and allow narrow edges next to paws and props.
            let scarf=0, dress=0, red=0, blue=0
            for(let y=350;y<498;y++) for(let x=182;x<338;x++){
                const p=offset(x,y)
                if (original[p+3]<220) continue
                const r=original[p],g=original[p+1],b=original[p+2]
                if (y<377 && r>154 && g<80 && b<80) {
                    scarf++
                    if (alpha(x,y)<128) red++
                }
                if (b>r+12 && b>g+6 && b<100) {
                    dress++
                    if (alpha(x,y)<128) blue++
                }
            }
            if (!scarf || red>scarf*.1 || !dress || blue>dress*.1) problems.push(id+' exposed uniform')
        })
        return problems
    }""", poses)
    assert not covered, covered
    def check_icons(outfit, lang):
        assert page.locator('.mode .miniBao').count() == (3 if has_course else 0)
        assert page.locator('.line .miniBao').count() == 1
        assert page.locator('.miniBao').evaluate_all(r"""(icons,id)=>icons.every(n=>
            n.dataset.outfit===id && n.hasAttribute('data-beret') &&
            n.querySelector('.baoExtras') && n.querySelector('.baoClip') &&
            getComputedStyle(n,'::before').backgroundImage.match(/url\(/g)?.length===(id==='may-68'?2:1) &&
            n.closest('[aria-hidden=true]'))""", outfit)
        assert page.locator('button[data-symbol]').evaluate_all("""(buttons,lang)=>buttons.every(b=>
            b.title && b.title===b.getAttribute('aria-label') &&
            (b.dataset.mode ? b.title===DAZIBAO_UI[lang][b.dataset.mode] &&
              b.querySelector('.modeLabel').innerText===b.title && b.querySelector('.modeLabel').offsetWidth>0 :
              b.querySelector('.symbol') && b.title===b.querySelector('.spokenLabel').textContent))""", lang)
    check_icons('may-68','en')
    page.locator('.choice input').first.check()
    record_mouth()
    page.locator('.line').click()
    page.locator('.bao[data-pose=read] .baoVoice').wait_for()
    page.locator('.bao[data-pose=welcome]').wait_for()
    assert set(page.evaluate('framesSeen.map(f=>f[0])')) == {'open','closed','round'}
    assert set(page.evaluate('framesSeen.map(f=>f[3])')) == {'read'}
    assert not page.locator('.baoEarned').count()
    assert page.evaluate("JSON.parse(localStorage['dazibao.bao.lines'])") == ['q03']
    page.locator('.bao').click()
    page.locator('.baoOption[data-outfit=red-guard]').click()
    page.reload()
    show(2, 'zh')
    check_icons('red-guard','zh')
    assert page.locator('.bao[data-outfit=red-guard] .baoClip').count() == 1
    page.locator('.choice input').last.check()
    record_mouth()
    page.locator('.line').click()
    page.locator('.bao[data-pose=class] .baoVoice').wait_for()
    page.locator('.bao[data-pose=welcome]').wait_for()
    wave = page.evaluate("framesSeen.filter(f=>f[2]==='').map(f=>f[1])")
    assert 'rotate(14 405 344)' in wave and len(wave) <= 3, wave
    assert not page.locator('.baoVoice,.baoEarned').count()
    page.locator('.bao').click()
    assert '红星' in page.locator('.baoClipTitle').inner_text()
    assert page.locator('.baoToggle[aria-pressed=true]').count() == 2
    assert '1 / 25' in page.locator('.baoHint').inner_text()
    page.keyboard.press('Escape')

    # Use the same finish event as the media player for the other milestones.
    # A picker that is already open must show newly available clips.
    page.evaluate("""async () => {
        const wardrobe=await (await fetch('bao/wardrobe.json')).json()
        window.sample=Bao.mount(document.body,wardrobe,
            {lang:'en', ui:DAZIBAO_UI.en, base:location.href})
        sample.open()
    }""")
    for n, line in enumerate(quotes['quotes'], 1):
        page.evaluate('id=>sample.finish(id)', line['id'])
        count = len(set([q['id'] for q in quotes['quotes'][:n]]+['q03']))
        assert page.locator('.baoPin:enabled').count() == sum(
            count>=goal for goal in [0,1,5,10,15,25])
    page.locator('[data-clip=mango]').click()
    assert 'Golden mango' in page.locator('.baoClipTitle').inner_text()
    page.locator('[data-clip=none]').click()
    assert not page.locator('.baoClip').count()
    page.keyboard.press('Escape')
    # Old clip IDs must select the replacement at the same level. Loading
    # a saved choice must never mark a lesson complete or unlock the next tier.
    for old, new, threshold in [
        ('blossom','star',1), ('bamboo','sponge',5), ('pave','sponge',5),
        ('bow','flag',10), ('moon','megaphone',15), ('hammer-sickle','megaphone',15),
        ('crown','mango',25), ('red-book','mango',25)
    ]:
        for count in (threshold - 1, threshold):
            lines = [q['id'] for q in quotes['quotes'][:count]]
            page.evaluate('''([saved, lines])=>{
                localStorage.setItem('dazibao.bao.clip',saved)
                localStorage.setItem('dazibao.bao.lines',JSON.stringify(lines))
            }''', [old, lines])
            page.reload()
            show(2)
            page.locator('.bao').click()
            selected = page.locator('.baoPin[aria-pressed=true]').get_attribute('data-clip')
            assert selected == (new if count == threshold else 'none'), (old, count)
            assert page.locator(f'[data-clip="{new}"]').is_disabled() == (count < threshold)
            assert page.evaluate("JSON.parse(localStorage['dazibao.bao.lines'])") == lines
            page.keyboard.press('Escape')
    print('Mouth frames, stop, one Class wave, unique lines, five unlocks and saved clip passed')
    assert not errors, errors
    print('Chromium with', 'APK assets' if apk else 'local files',
          'passed 25 lessons, both languages, voice credits, Bao placement, reduced motion, writing, focus, character audio and timed highlights in 4 playback modes')
    browser.close()
