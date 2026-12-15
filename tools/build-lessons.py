"""Checked syllable boundaries for the curated pinyin. No transliteration."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'desktop/src/lesson'
# A slash splits a word. Spaces preserve the editor's word boundaries.
SEGMENTS = """
xīng/xīng zhī huǒ kě/yǐ liáo yuán
méi/yǒu diào/chá jiù méi/yǒu fā/yán/quán
wèi rén/mín fú/wù
yī/qiè fǎn/dòng/pài dōu shì zhǐ lǎo/hǔ
qiāng/gǎn/zi lǐ/miàn chū zhèng/quán
gé/mìng bù shì qǐng/kè chī/fàn
xū/xīn shǐ rén jìn/bù jiāo/ào shǐ rén luò/hòu
xià/dìng jué/xīn bù pà xī/shēng pái/chú wàn nán qù zhēng/qǔ shèng/lì
hǎo/hǎo xué/xí tiān/tiān xiàng shàng
bǎi huā qí fàng bǎi jiā zhēng míng
zì/jǐ dòng/shǒu fēng yī zú shí
bù dào Cháng/chéng fēi hǎo/hàn
shì/shàng wú nán shì zhǐ/yào kěn dēng/pān
wài/yīn shì biàn/huà de tiáo/jiàn nèi/yīn shì biàn/huà de gēn/jù
nǐ yào zhī/dào lí/zi de zī/wèi nǐ jiù děi biàn/gé lí/zi qīn/kǒu chī yī chī
dú/shū shì xué/xí shǐ/yòng yě shì xué/xí ér/qiě shì gèng zhòng/yào de xué/xí
zhàn/lüè shàng miǎo/shì dí/rén zhàn/shù shàng zhòng/shì dí/rén
dí jìn wǒ tuì dí zhù wǒ rǎo dí pí wǒ dǎ dí tuì wǒ zhuī
tuán/jié jǐn/zhāng yán/sù huó/pō
yī gè rén zuò diǎn hǎo/shì bìng bù nán nán de shì yī/bèi/zi zuò hǎo/shì
shí shì qiú shì
rén bù fàn wǒ wǒ bù fàn rén
zhī/shi de wèn/tí shì yī gè kē/xué wèn/tí lái bu dé bàn diǎn de xū/wěi hé jiāo/ào
shì/jiè shì nǐ/men de yě shì wǒ/men de dàn/shì guī/gēn jié/dǐ shì nǐ/men de
rén/jiān zhèng/dào shì cāng/sāng
""".strip().splitlines()


def tone(py):
    return next((i for i, marks in enumerate(['āēīōūǖ','áéíóúǘ','ǎěǐǒǔǚ','àèìòùǜ'], 1)
                 if any(c in marks for c in py.lower())), 0)


def lesson(q):
    line = SEGMENTS[int(q['id'][1:]) - 1]
    if line.replace('/', '') != re.sub("[,']", '', q['pinyin']):
        raise ValueError(f"Review pinyin boundaries in {q['id']}")
    groups = [(i, s) for i, word in enumerate(line.split()) for s in word.split('/')]
    chars = re.findall(r'([一-鿿])([。，、]?)', q['zh'])
    tiles = []
    for (word, py), (ch, mark) in zip(groups, chars, strict=True):
        # A weak suffix can have a full tone when pronounced on its own.
        solo = {'zi':'zǐ','shi':'shí','bu':'bù'}.get(py, py.lower())
        tiles.append(dict(ch=ch, py=py, word=word, mark=mark, tone=tone(py),
                          solo=solo, audio=f'u{ord(ch):x}{tone(solo)}'))
    for i, t in enumerate(tiles):
        spoken = t['tone']
        if not t['mark'] and i+1 < len(tiles):
            nxt = tiles[i+1]['tone']
            if t['ch'] == '一':
                spoken = 0 if i and tiles[i-1]['ch'] == tiles[i+1]['ch'] else (2 if nxt == 4 else 4)
            elif t['ch'] == '不' and spoken == 4 and nxt == 4:
                spoken = 2
            elif spoken == nxt == 3:
                # 纸 | 老虎 and 点 | 好事 have a 1 + 2 grouping.
                if i+2 >= len(tiles) or tiles[i+2]['tone'] != 3 or tiles[i+1]['mark']:
                    spoken = 2
        t['spoken'] = spoken
    return tiles


if __name__ == '__main__':
    quotes = json.loads((ROOT/'quotes/quotes.json').read_text(encoding='utf8'))['quotes']
    data = {q['id']: lesson(q) for q in quotes}
    (OUT/'lessons.json').write_text(json.dumps(data, ensure_ascii=False, indent=1)+'\n', encoding='utf8')
