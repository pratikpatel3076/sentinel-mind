import React, { useRef, useState, useEffect } from 'react';
import { analyzeStudent } from '../api/client';
import './VoiceRecorder.css';

const CLIP_MS = 3000;

function recordClip(stream) {
  return new Promise((resolve, reject) => {
    const recorder = new MediaRecorder(stream);
    const chunks = [];
    recorder.ondataavailable = (e) => chunks.push(e.data);
    recorder.onerror = () => reject(new Error('Audio recording failed'));
    recorder.onstop = () => resolve(new Blob(chunks, { type: recorder.mimeType }));
    recorder.start();
    setTimeout(() => {
      if (recorder.state !== 'inactive') recorder.stop();
    }, CLIP_MS);
  });
}

export default function VoiceRecorder({ studentId, onResult }) {
  const [status, setStatus] = useState('idle');
  const [error, setError] = useState(null);
  const streamRef = useRef(null);
  const openRef = useRef(true);

  const releaseMic = () => {
    if (streamRef.current) streamRef.current.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
  };

  // Choosing another student closes this recorder: release the mic and send nothing.
  useEffect(() => {
    openRef.current = true;
    return () => {
      openRef.current = false;
      releaseMic();
    };
  }, []);

  const record = async () => {
    setError(null);
    setStatus('recording');
    try {
      streamRef.current = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!openRef.current) return releaseMic();
      const clip = await recordClip(streamRef.current);
      releaseMic();
      if (!openRef.current) return;
      setStatus('analyzing');
      await analyzeStudent(studentId, clip);
      if (openRef.current) onResult();
    } catch (err) {
      releaseMic();
      if (err.name === 'NotAllowedError') setError('Microphone access denied. Please grant permission.');
      else setError(err.response?.data?.detail || err.message);
    }
    setStatus('idle');
  };

  const label = { idle: 'Record 3 seconds', recording: 'Recording...', analyzing: 'Analyzing...' }[status];

  return (
    <div className="voice-recorder">
      <button onClick={record} disabled={status !== 'idle'}>{label}</button>
      <p>
        Guesses the emotion expressed in the clip. It does not measure stress, and it is not for
        monitoring students.
      </p>
      {error && <p className="voice-recorder-error" role="alert">{error}</p>}
    </div>
  );
}
