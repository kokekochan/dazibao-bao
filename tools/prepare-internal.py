"""Make one self-contained internal build tree from the files in a clean checkout."""
from pathlib import Path
import shutil
import subprocess
import tempfile

from course_data import DATA, ROOT, compact, compile_course, load_strokes, load_voices, require
from lesson_assets import stage_daily

OUTPUT = ROOT / '.cache/internal'


def english_reader(chapters):
    # Use the same quotation boundaries as the course in the legacy search view.
    return dict(title='Quotations from Chairman Mao Tse-tung',
                edition='Chinese and English', source='Bilingual edition',
                chapters=[dict(n=c['n'], title=c['enTitle'],
                               quotes=[dict(id=q['id'], text=q['en']['text'], source=q['en']['source'])
                                       for q in c['quotes']]) for c in chapters])


def prepare():
    subprocess.run(['node', 'tools/check-internal.mjs'], cwd=ROOT, check=True)
    course, wanted = compile_course()
    OUTPUT.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUTPUT.parent) as temp:
        stage = Path(temp)
        stage_daily(stage)
        lesson = stage/'web/lesson'
        load_strokes(course, lesson/'strokes')
        load_voices(wanted, stage/'audio')
        for ch, readings in course['cards'].items():
            for reading in readings:
                for ext in ('.m4a', '.opus'):
                    require((stage/'audio'/(reading['audio']+ext)).is_file(), f'Missing {ch} {reading["py"]}')
        (lesson/'course.json').write_text(compact(course), encoding='utf-8')
        shutil.copyfile(DATA/'Privacy.txt', lesson/'licenses/Privacy.txt')
        (stage/'book').mkdir()
        (stage/'book/book.json').write_text(compact(english_reader(course['chapters'])), encoding='utf-8')
        subprocess.run(['node', 'tools/check-content.mjs', '--internal', str(stage)], cwd=ROOT, check=True)
        if OUTPUT.exists():
            shutil.rmtree(OUTPUT)
        stage.rename(OUTPUT)
    print(f'Prepared 33 chapters, 427 passages and {len(course["cards"])} cards in {OUTPUT}')


if __name__ == '__main__':
    prepare()
