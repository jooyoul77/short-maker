import React from 'react';
import {Cut} from '../data';
import {FONT, abs, el, prog, mo} from '../util';

export const NewsChiron: React.FC<{cut: Cut; frame: number}> = ({cut, frame}) => {
  const bandStyle = {
    position: 'absolute',
    left: 0,
    top: 970,
    width: 1920,
    height: 94,
    background: 'linear-gradient(to right, rgba(9,13,28,0.94), rgba(9,13,28,0.84))',
  };

  const badgeStyle = {
    position: 'absolute',
    left: 48,
    top: 995,
    width: 30,
    height: 44,
    borderRadius: 6,
    backgroundColor: '#e0261c',
    color: 'white',
    fontWeight: 'bold',
    fontSize: '30px',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
  };

  const chironText = el(cut, 'chiron').text;
  const chironStyle = {
    position: 'absolute',
    left: 168,
    top: 1000,
    width: 1680,
    height: 44,
    lineHeight: '44px',
    fontSize: '36px',
    color: el(cut, 'chiron').color,
    whiteSpace: 'nowrap',
  };

  const motion = mo(cut, 'chiron_settle');
  const p = motion ? prog(frame, motion.start, motion.end) : 1;
  const opacity = 0.6 + 0.4 * p;
  const translateY = 8 * (1 - p);

  return (
    <div style={abs({left: 0, top: 0, width: 1920, height: 1000})}>
      <div style={bandStyle}>
        <div style={badgeStyle}>{el(cut, 'rail').labels[active]}</div>
        <div style={{...chironStyle, opacity, transform: `translateY(${translateY}px)`}}>
          {chironText}
        </div>
      </div>
    </div>
  );
};