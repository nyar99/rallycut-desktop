"""Broadcast score graphic, drawn in the SDR frame before encoding."""
import re
import sys
from pathlib import Path


def validate_cards(cards, count):
    if not isinstance(cards,list) or len(cards)!=count:
        raise ValueError('Every section needs a scoreboard.')
    for card in cards:
        if not isinstance(card,dict) or set(card)!={'names','games','points','caption','serve'} or card['serve'] not in ('A','B',''):
            raise ValueError('Invalid scoreboard')
        for k in ('names','games','points'):
            if not isinstance(card[k],list) or len(card[k])!=2:
                raise ValueError('Expected two players')
        for name in card['names']:
            if (not isinstance(name, str) or not 1 <= len(name) <= 12
                    or not all(c.isalnum() or c in " .-’" for c in name)):
                raise ValueError('Invalid player name')
        for text in [*card['games'],*card['points'],card['caption']]:
            if not isinstance(text,str) or not re.fullmatch(r'[A-Z0-9 .-]{1,15}',text):
                raise ValueError('Invalid scoreboard text')
    return cards


def name_size(name):
    # Reserve 140px before the serve marker, including for wide initials.
    width = sum(1.1 if c in 'MW' or not c.isascii() else
                0.45 if c in 'I .-' else 0.85 for c in name)
    return min(26, int(140 / width))


STROKES = {'Serve', 'Overhead', 'Volley'} | {
    side + suffix for side in ('Forehand', 'Backhand')
    for suffix in ('', ' slice', ' volley', ' slice volley')
}


def graphic(card,enable=None,speed=None,stroke=''):
    # Units below refer to a 1920 x 1080 broadcast frame.
    filters=[]
    gate='' if not enable else ":enable='"+enable+"'"
    def box(x,y,w,h,color):
        filters.append(f'drawbox=x=iw*{x}/1920:y=ih*{y}/1080:w=iw*{w}/1920:h=ih*{h}/1080:color=0x{color}:t=fill'+gate)
    if sys.platform=='darwin':
        path='/System/Library/Fonts/Supplemental/Arial Bold.ttf'
    elif sys.platform=='win32':
        path='C:/Windows/Fonts/arialbd.ttf'
    else:
        path='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
    font="fontfile='"+path.replace(':',r'\:')+"'" if Path(path).exists() else "font='Sans Bold'"
    def text(label,x,y,size,color='FFFFFF',center=False):
        align='-text_w/2' if center else ''
        filters.append(f"drawtext={font}:text='{label}':expansion=none:fontcolor=0x{color}:fontsize=h*{size}/1080:x=w*{x}/1920{align}:y=h*{y}/1080-text_h/2"+gate)
    if speed is not None or stroke:
        width = max(180, 36 + 16*len(stroke))
        height = 102 if speed and stroke else 68
        left = 1864-width
        center = left+width/2
        box(left+4,64,width,height,'031321@0.45')
        box(left,60,width,height,'0D2849')
        box(left,60,width,5,'41E2DB')
        if stroke:
            text(stroke,center,91 if speed else 96,26,'FFFFFF',True)
        if speed:
            text(speed,center,131 if stroke else 96,34,'BDF943',True)
        return ','.join(filters)
    box(60,64,328,140,'031321@0.45')
    box(56,60,328,36,'071A32')
    box(56,60,6,36,'41E2DB')
    text(card['caption'],77,78,18,'9CF6EE')
    for i in range(2):
        y=96+i*52
        box(56,y,328,52,'0D2849' if i==0 else '102F53')
        box(56,y,6,52,['419FFF','F1F5FE'][i])
        box(249,y,60,52,'1B446C')
        box(309,y,75,52,'BDF943')
        text(card['names'][i],78,y+26,name_size(card['names'][i]))
        if card['serve']=='AB'[i]:
            box(224,y+21,10,10,'BDF943')
        text(card['games'][i],279,y+26,29,center=True)
        text(card['points'][i],346,y+26,28,'0A203B',True)
    box(56,147,328,2,'071A32@0.7')
    return ','.join(filters)


def overlay(card,final=None,duration=0):
    if not final or final==card:return graphic(card)
    switch=max(.1,duration-min(.8,duration*.18))
    return graphic(card,f'lt(t,{switch:.3f})')+','+graphic(final,f'gte(t,{switch:.3f})')


def validate_speeds(data, clips):
    if data is None:
        return None
    if (not isinstance(data,dict) or data.get('unit') not in ('mph','km/h')
            or not isinstance(data.get('rows'),list) or len(data['rows'])!=len(clips)):
        raise ValueError('Invalid speed overlay.')
    for rows,(a,b) in zip(data['rows'],clips):
        if not isinstance(rows,list) or len(rows)>150:
            raise ValueError('Invalid speed list.')
        previous = 0
        for row in rows:
            if (not isinstance(row,list) or len(row) not in (3,4)
                    or any(type(n) not in (float,int) for n in row[:2])
                    or not previous<=row[0]<row[1]<=b-a+.001
                    or (row[2] is None and len(row)==3)
                    or (row[2] is not None and (type(row[2]) is not int or not 1<=row[2]<=250))
                    or (len(row)==4 and (not isinstance(row[3],str) or row[3] not in STROKES))):
                raise ValueError('Invalid speed or timing.')
            previous = row[1]
    return data


def speed_overlay(rows,unit):
    return ','.join(graphic(None,f'gte(t,{start:.4f})*lt(t,{end:.4f})',
                            f'{speed} {unit}' if speed is not None else None,
                            label[0] if label else '')
                    for start,end,speed,*label in rows)
