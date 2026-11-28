import sys
sys.path.insert(0, 'source')
from billdecoder.imaging import preprocess, make_tiles
import os
from PIL import Image
import io

bills = [
    'data/train/bills/KESC_0008.png',
    'data/train/bills/KESC_0004.png',
    'data/train/bills/LESCO_0005.png',
    'data/train/bills/LESCO_0006.png',
    'data/train/bills/IESCO_0004.jpg',
]
os.makedirs('runs/preview', exist_ok=True)
for b in bills:
    try:
        png, mime = preprocess(b, deskew=True)
        img = Image.open(io.BytesIO(png))
        name = os.path.basename(b).split('.')[0]
        img.save(f'runs/preview/{name}_processed.png')
        tiles = make_tiles(png)
        print(f'OK {name}: {img.size}, {len(png)//1024}KB, {len(tiles)} tiles')
    except Exception as e:
        print(f'FAIL {b}: {e}')
print('DONE')
