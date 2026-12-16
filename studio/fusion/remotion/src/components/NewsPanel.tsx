import React from 'react';
import { abs, FONT, lin } from '../util';
import { El, Palette } from '../data';

export const NewsPanel: React.FC<{ el: El; frame: number }> = ({ el, frame }) => {
  const [opacity, setOpacity] = React.useState(0);
  const [translateY, setTranslateY] = React.useState(12);

  React.useEffect(() => {
    if (el.in && frame >= el.in && frame <= el.in + 10) {
      const progress = Math.min(1, (frame - el.in) / 10);
      setOpacity(progress);
      setTranslateY(12 * (1 - progress));
    }
  }, [frame, el.in]);

  return (
    <div
      style={{
        ...abs(el.rect),
        background: `rgba(15,23,35,${el.alpha})`,
        borderRadius: 18,
        border: '2px solid rgba(243,234,214,0.22)',
        boxSizing: 'border-box',
        position: 'absolute',
        opacity,
        transform: `translateY(${translateY}px)`,
      }}
    >
      {el.accent && (
        <div
          style={{
            position: 'absolute',
            left: 6,
            top: 0,
            bottom: 0,
            width: 6,
            backgroundColor: '#f6cf55',
          }}
        />
      )}
      {el.header && (
        <div
          style={{
            color: '#f3ead6',
            fontSize: 30,
            padding: '0 12px',
            fontWeight: 'bold',
          }}
        >
          {el.header}
        </div>
      )}
      {el.lines && (
        <div
          style={{
            color: '#f3ead6',
            fontSize: 40,
            padding: '0 12px',
            lineHeight: '1.2',
          }}
        >
          {el.lines.map((line, index) => (
            <div key={index}>{line}</div>
          ))}
        </div>
      )}
    </div>
  );
};

export const NewsTicker: React.FC<{ text: string; frame: number; speed: number; size: number }> = ({ text, frame, speed, size }) => {
  const fullText = `${text}&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;${text}&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`;
  const textWidth = fullText.length * size * 0.62;
  const translateX = -((speed * frame) % textWidth);

  return (
    <div
      style={{
        position: 'absolute',
        left: 0,
        top: 916,
        width: 1920,
        height: 54,
        background: 'rgba(15,23,35,0.92)',
        borderTop: '2px solid rgba(243,234,214,0.30)',
      }}
    >
      <div
        style={{
          color: '#f2f6fb',
          fontSize: 30,
          whiteSpace: 'nowrap',
          lineHeight: '54px',
          padding: '0 12px',
          transform: `translateX(${translateX}px)`,
        }}
      >
        {fullText}
      </div>
    </div>
  );
};