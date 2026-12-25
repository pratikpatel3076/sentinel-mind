import React, { useState } from 'react';
import { useStudentHistory } from '../hooks/useStudentHistory';
import EmotionBars from './EmotionBars';
import PastResults from './PastResults';
import VoiceRecorder from './VoiceRecorder';
import './DetailPanel.css';

export default function DetailPanel({ studentId }) {
  const [refreshTrigger, setRefreshTrigger] = useState(0);
  const { history, loading, error } = useStudentHistory(studentId, refreshTrigger);
  const latest = history[0];

  return (
    <div className="detail-panel">
      <div className="detail-header">
        <h2 className="detail-title">{studentId}</h2>
        <div className="detail-subtitle">
          {latest ? `Last updated: ${new Date(latest.timestamp).toLocaleString()}` : 'No data yet'}
        </div>
      </div>
      {error && <div className="detail-error">{error}</div>}
      {loading && !history.length && <div className="detail-loading">Loading history...</div>}
      {!error && (!loading || history.length > 0) && (
        <div className="detail-body">
          <EmotionBars probabilities={latest?.probabilities} />
          <PastResults history={history} />
        </div>
      )}
      <VoiceRecorder studentId={studentId} onResult={() => setRefreshTrigger((t) => t + 1)} />
    </div>
  );
}
