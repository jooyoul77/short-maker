import { CSSProperties, ReactElement } from 'react';
import { Cut, El, Motion } from '../data';
import { el, ease, mo, prog, skin } from '../util';

export const ArticleHighlight = ({ cut, frame, sk }: { cut: Cut; frame: number; sk: any }): ReactElement => {
  const article = el(cut, 'article');
  const article_in = mo(cut, 'article_in');
  const zoom = mo(cut, 'zoom');
  const hl_swipe = mo(cut, 'hl_swipe');

  const opacity = prog(frame, article_in);
  const translateX = prog(frame, article_in) * -26;

  const z = zoom.from + (zoom.to - zoom.from) * prog(frame, zoom);
  const ox = 446;
  const oy = 322;
  const scale = z;
  const translate = (
    (446 - ox) / z +
    (334 - oy) / z
  );

  const style: CSSProperties = {
    position: 'absolute',
    left: article.rect[0],
    top: article.rect[1],
    width: article.rect[2],
    height: article.rect[3],
    overflow: 'hidden',
    borderRadius: sk.panel_radius,
    border: '3px solid ' + el(cut, 'rule').color,
    backgroundColor: el(cut, 'paper').color,
    opacity: opacity,
    transform: `scale(${scale}) translate(${translate}px, 0px)`,
    transformOrigin: `${ox} ${oy}`,
    transform: `translateX(${translateX}px)`,
  };

  return (
    <div style={style}>
      <div style={{
        position: 'absolute',
        top: 0,
        left: 0,
        width: '100%',
        height: '104px',
        backgroundColor: el(cut, 'band').color,
        borderBottom: '6px solid ' + el(cut, 'rule').color,
      }}>
        <div style={{
          position: 'absolute',
          left: 32,
          top: 26,
          fontSize: 44,
          fontWeight: 'bold',
          color: '#fff',
        }}>
          {el(cut, 'masthead').text}
        </div>
        <div style={{
          position: 'absolute',
          right: 32,
          top: 26,
          fontSize: 26,
          color: '#c9d6e6',
        }}>
          {el(cut, 'meta').text}
        </div>
      </div>
      <div style={{
        position: 'absolute',
        left: 40,
        top: 128,
        fontSize: 54,
        fontWeight: 'bold',
        lineHeight: 62,
        width: 'calc(100% - 80px)',
      }}>
        {el(cut, 'headline').text}
      </div>
      <div style={{
        position: 'absolute',
        left: 40,
        top: 192,
        fontSize: 54,
        fontWeight: 'bold',
        lineHeight: 62,
        width: 'calc(100% - 80px)',
      }}>
        {el(cut, 'headline2').text}
      </div>
      <div style={{
        position: 'absolute',
        left: 40,
        top: 264,
        fontSize: 30,
        lineHeight: 46,
        width: 'calc(100% - 80px)',
        marginBottom: '12px',
      }}>
        {el(cut, 'paras').text.split(' ').map((word, index) => (
          <span key={index} style={{
            display: 'inline-block',
            position: 'relative',
            marginRight: '4px',
          }}>
            {word}
            {index === 0 && (
              <div style={{
                position: 'absolute',
                left: 0,
                top: '0.3em',
                height: '0.6em',
                width: `${prog(frame, hl_swipe) * 100}%`,
                backgroundColor: 'rgba(255, 255, 255, 0.62)',
                zIndex: -1,
              }}></div>
            )}
          </span>
        ))}
      </div>
      <div style={{
        position: 'absolute',
        left: 40,
        top: 612,
        borderBottom: '6px solid #d9cdb4',
      }}>
        <div style={{
          position: 'absolute',
          left: 0,
          top: 626,
          fontSize: 22,
          color: el(cut, 'muted').color,
        }}>
          출처: 이데일리 · 원·엔 재정환율
        </div>
      </div>
    </div>
  );
};