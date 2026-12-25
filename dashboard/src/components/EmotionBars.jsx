import React from 'react';
import { capitalize, percent } from '../emotions';
import './EmotionBars.css';

export default function EmotionBars({ probabilities }) {
  return (
    <div className="emotion-bars">
      <div className="emotion-bars-header">LATEST GUESS</div>
      {probabilities ? (
        <dl>
          {Object.entries(probabilities).map(([emotion, p]) => (
            <div className="emotion-row" key={emotion}>
              <dt>{capitalize(emotion)}</dt>
              <dd>
                <span className="emotion-track">
                  <span className="emotion-fill" style={{ width: `${p * 100}%` }} />
                </span>
                <span className="emotion-value">{percent(p)}</span>
              </dd>
            </div>
          ))}
        </dl>
      ) : (
        <div className="emotion-bars-empty">No recordings yet</div>
      )}
    </div>
  );
}
