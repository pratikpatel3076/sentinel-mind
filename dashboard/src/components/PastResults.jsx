import React from 'react';
import { capitalize, percent } from '../emotions';
import './PastResults.css';

export default function PastResults({ history }) {
  return (
    <div className="past-results">
      <div className="past-results-header">PAST RESULTS</div>
      {history.length === 0 ? (
        <div className="past-results-empty">No past results</div>
      ) : (
        <ol>
          {history.map((h) => (
            <li key={h.timestamp}>
              <span>{capitalize(h.emotion)}</span>
              <span className="past-results-value">{percent(h.probabilities[h.emotion])}</span>
              <time dateTime={h.timestamp}>{new Date(h.timestamp).toLocaleString()}</time>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
