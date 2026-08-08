import React, { useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { api, Caption, Project, Run } from './api';
import './style.css';

const uid = () => crypto.randomUUID();

function AppShell() {
  const [runs, setRuns] = useState<Run[]>([]);
  const [run, setRun] = useState('');
  const [project, setProject] = useState<Project | null>(null);
  const [media, setMedia] = useState<string | null>(null);
  const [selected, setSelected] = useState('');
  const [playhead, setPlayhead] = useState(0);
  const [zoom, setZoom] = useState(80);
  const [scroll, setScroll] = useState(0);
  const [status, setStatus] = useState('起動中…');
  const [error, setError] = useState('');
  const [draftText, setDraftText] = useState('');
  const [isExporting, setIsExporting] = useState(false);

  const videoRef = useRef<HTMLVideoElement>(null);
  const timelineRef = useRef<HTMLDivElement>(null);
  const draftTimer = useRef<number | null>(null);

  const selectedRun = runs.find(x => x.run_id === run);
  const selectedCaption = project?.captions.find(c => c.id === selected) || null;

  // 初期ロード
  useEffect(() => {
    api.runs()
      .then(r => {
        setRuns(r);
        const ready = r.find(x => x.timeline_ready);
        if (ready) setRun(ready.run_id);
        setStatus(ready ? '準備完了' : 'Timeline v2 runを選択してください');
      })
      .catch(e => setError(e.message));
  }, []);

  // Run切替時プロジェクト取得
  useEffect(() => {
    if (!run) return;
    api.project(run)
      .then(x => {
        setProject(x.project);
        setMedia(x.media_url);
        const firstId = x.project.captions[0]?.id || '';
        setSelected(firstId);
        setDraftText(x.project.captions[0]?.display_text || '');
        setStatus(`保存済み (revision ${x.project.revision})`);
      })
      .catch(e => setError(e.message));
  }, [run]);

  // 選択字幕が変わったら draftText を更新
  useEffect(() => {
    if (selectedCaption) {
      setDraftText(selectedCaption.display_text);
    }
  }, [selectedCaption?.id]);

  const duration = project?.captions.at(-1)?.end || 1;
  const visibleStart = scroll / zoom;
  const visibleEnd = visibleStart + (timelineRef.current?.clientWidth || 900) / zoom;

  const visible = useMemo(
    () => project?.captions.filter(c => c.end >= visibleStart - 2 && c.start <= visibleEnd + 2) || [],
    [project, visibleStart, visibleEnd]
  );

  const applyCommand = async (body: Record<string, unknown>) => {
    if (!project) return;
    setStatus('保存中…');
    setError('');
    try {
      const next = await api.command(run, { command_id: uid(), base_revision: project.revision, ...body });
      setProject(next);
      setStatus(`保存済み (revision ${next.revision})`);
    } catch (e) {
      setError((e as Error).message);
      setStatus('保存失敗');
    }
  };

  const handleHistory = async (kind: 'undo' | 'redo') => {
    if (!run) return;
    try {
      const next = await api[kind](run);
      setProject(next);
      const nextSelected = next.captions.find(c => c.id === selected) || next.captions[0] || null;
      if (nextSelected) {
        setSelected(nextSelected.id);
        setDraftText(nextSelected.display_text);
      }
      setStatus(`${kind.toUpperCase()} 完了 (revision ${next.revision})`);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const renderPreview = async () => {
    if (!run) return;
    setStatus('30秒Preview書き出し中…');
    setError('');
    try {
      const start = selectedCaption?.start ?? playhead;
      const end = Math.min(duration, start + 30);
      const result = await api.render(run, start, end);
      setMedia(result.media_url);
      setStatus(`Preview生成完了 (revision ${result.revision})`);
    } catch (e) {
      setError((e as Error).message);
      setStatus('Preview書き出し失敗');
    }
  };

  const exportFullVideo = async () => {
    if (!run || !project) return;
    setIsExporting(true);
    setStatus('正式動画書き出し中… (FFmpeg)');
    setError('');
    try {
      const result = await api.export(run, project.revision);
      setMedia(result.media_url);
      setStatus(`正式書き出し完了！(revision ${result.revision})`);
    } catch (e) {
      setError((e as Error).message);
      setStatus('正式書き出し失敗');
    } finally {
      setIsExporting(false);
    }
  };

  const prepareTimeline = async () => {
    if (!run) return;
    setStatus('Timelineを安全に準備中…');
    setError('');
    try {
      const report = await api.prepare(run);
      const nextRuns = await api.runs();
      setRuns(nextRuns);
      if (report.state === 'ready') {
        const loaded = await api.project(run);
        setProject(loaded.project);
        setMedia(loaded.media_url);
        setSelected(loaded.project.captions[0]?.id || '');
        setStatus(`${report.caption_count}字幕 / ${report.word_count} words を準備しました`);
      } else {
        setProject(null);
        setStatus(`準備結果: ${report.state}`);
        setError('元runは保全されています。migration reportを確認してください。');
      }
    } catch (e) {
      setError((e as Error).message);
      setStatus('Timeline準備失敗');
    }
  };

  const seekToCaption = (caption: Caption) => {
    setSelected(caption.id);
    setDraftText(caption.display_text);
    setPlayhead(caption.start);
    if (videoRef.current) {
      videoRef.current.currentTime = caption.start;
    }
  };

  const selectedIndex = project?.captions.findIndex(c => c.id === selected) ?? -1;
  const leftCaption = selectedIndex > 0 ? project!.captions[selectedIndex - 1] : null;
  const rightCaption = selectedIndex >= 0 && selectedIndex < project!.captions.length - 1 ? project!.captions[selectedIndex + 1] : null;

  // テキストドラフト変更 & オートセーブ (800ms)
  const handleTextChange = (text: string) => {
    setDraftText(text);
    if (draftTimer.current) window.clearTimeout(draftTimer.current);
    draftTimer.current = window.setTimeout(() => {
      if (selectedCaption && text !== selectedCaption.display_text) {
        applyCommand({ type: 'UpdateCaptionText', caption_id: selectedCaption.id, display_text: text });
      }
    }, 800);
  };

  const saveTextImmediate = () => {
    if (draftTimer.current) window.clearTimeout(draftTimer.current);
    if (selectedCaption && draftText !== selectedCaption.display_text) {
      applyCommand({ type: 'UpdateCaptionText', caption_id: selectedCaption.id, display_text: draftText });
    }
  };

  // キーボードショートカット
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'z') {
        e.preventDefault();
        handleHistory(e.shiftKey ? 'redo' : 'undo');
      }
      if (e.code === 'Space' && document.activeElement?.tagName !== 'TEXTAREA') {
        e.preventDefault();
        if (videoRef.current?.paused) {
          videoRef.current.play();
        } else {
          videoRef.current?.pause();
        }
      }
      if (e.altKey && selectedCaption && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
        e.preventDefault();
        const boundary = selectedCaption.end_word_id + (e.key === 'ArrowLeft' ? -1 : 1);
        if (rightCaption) {
          applyCommand({
            type: 'MoveBoundary',
            left_id: selectedCaption.id,
            right_id: rightCaption.id,
            boundary_word_id: boundary,
          });
        }
      }
      if (e.key === 's' && selectedCaption && document.activeElement?.tagName !== 'TEXTAREA') {
        e.preventDefault();
        const midWord = Math.floor((selectedCaption.start_word_id + selectedCaption.end_word_id) / 2);
        if (midWord > selectedCaption.start_word_id && selectedCaption.text_status === 'as_transcribed') {
          applyCommand({ type: 'SplitCaption', caption_id: selectedCaption.id, after_word_id: midWord });
        }
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  });

  return (
    <div className="app">
      {/* Header */}
      <header>
        <div className="title-area">
          <strong>Clip Automation Unified Editor</strong>
          <select
            value={run}
            onChange={e => {
              setRun(e.target.value);
              setProject(null);
              setError('');
            }}
          >
            {runs.map(r => (
              <option key={r.run_id} value={r.run_id}>
                {r.run_id}
                {r.timeline_ready ? '' : ` (${r.state})`}
              </option>
            ))}
          </select>
        </div>

        <div className="status-badge">{status}</div>

        <div className="button-group">
          {selectedRun && !selectedRun.timeline_ready && (
            <button className="primary" onClick={prepareTimeline}>
              安全に準備
            </button>
          )}
          <button disabled={!project} onClick={() => handleHistory('undo')}>
            Undo
          </button>
          <button disabled={!project} onClick={() => handleHistory('redo')}>
            Redo
          </button>
          <button className="secondary" disabled={!media || !project} onClick={renderPreview}>
            30秒Preview
          </button>
          <button className="primary" disabled={!project || isExporting} onClick={exportFullVideo}>
            {isExporting ? '書き出し中…' : '正式Export'}
          </button>
        </div>
      </header>

      {/* Error alert */}
      {error && (
        <div className="error">
          <span>エラー: {error}</span>
          <button onClick={() => setError('')}>閉じる</button>
        </div>
      )}

      {/* Main Workspace */}
      <main>
        {/* Project Browser */}
        <aside className="browser">
          <h3>Media / Runs</h3>
          <div className="run-list">
            {runs.map(r => (
              <button
                key={r.run_id}
                className={r.run_id === run ? 'active' : ''}
                onClick={() => {
                  setRun(r.run_id);
                  setProject(null);
                  setError('');
                }}
              >
                <strong>{r.run_id}</strong>
                <small>{r.timeline_ready ? '編集可能 (ready)' : r.state}</small>
              </button>
            ))}
          </div>
        </aside>

        {/* Preview Monitor */}
        <section className="preview">
          <div className="monitor">
            {media ? (
              <video
                ref={videoRef}
                src={api.media(media)}
                controls
                onTimeUpdate={e => {
                  const t = e.currentTarget.currentTime;
                  setPlayhead(t);
                  const activeCap = project?.captions.find(x => t >= x.start && t < x.end);
                  if (activeCap && activeCap.id !== selected) {
                    setSelected(activeCap.id);
                  }
                }}
              />
            ) : (
              <div className="no-media">proxy動画なし（字幕テキスト編集のみ可能）</div>
            )}
            <div className="captionOverlay">
              {project?.captions.find(c => playhead >= c.start && playhead < c.end)?.display_text}
            </div>
          </div>
        </section>

        {/* Caption Inspector */}
        <aside className="inspector">
          <h3>Caption Inspector</h3>
          {selectedCaption ? (
            <>
              <label>
                表示テキスト
                <textarea
                  value={draftText}
                  onChange={e => handleTextChange(e.target.value)}
                  onBlur={saveTextImmediate}
                  onKeyDown={e => {
                    if (e.ctrlKey && e.key === 'Enter') {
                      e.preventDefault();
                      saveTextImmediate();
                    }
                    if (e.key === 'Escape') {
                      setDraftText(selectedCaption.display_text);
                    }
                  }}
                />
              </label>
              <button className="primary" onClick={saveTextImmediate}>
                文字を保存 (Ctrl+Enter)
              </button>

              <dl className="meta">
                <dt>認識原文 (source)</dt>
                <dd>{selectedCaption.source_text}</dd>
                <dt>対応時間</dt>
                <dd>
                  {selectedCaption.start.toFixed(2)}s – {selectedCaption.end.toFixed(2)}s
                </dd>
                <dt>Word ID 範囲</dt>
                <dd>
                  {selectedCaption.start_word_id} – {selectedCaption.end_word_id}
                </dd>
                <dt>ステータス</dt>
                <dd>{selectedCaption.text_status}</dd>
              </dl>

              <div className="actions">
                <button
                  disabled={
                    selectedCaption.start_word_id === selectedCaption.end_word_id ||
                    selectedCaption.text_status !== 'as_transcribed'
                  }
                  onClick={() =>
                    applyCommand({
                      type: 'SplitCaption',
                      caption_id: selected,
                      after_word_id: Math.floor((selectedCaption.start_word_id + selectedCaption.end_word_id) / 2),
                    })
                  }
                >
                  Split
                </button>
                <button
                  disabled={!rightCaption}
                  onClick={() =>
                    rightCaption &&
                    applyCommand({ type: 'MergeCaptions', left_id: selected, right_id: rightCaption.id })
                  }
                >
                  Merge →
                </button>
                <button
                  disabled={!rightCaption}
                  onClick={() =>
                    rightCaption &&
                    applyCommand({
                      type: 'MoveBoundary',
                      left_id: selected,
                      right_id: rightCaption.id,
                      boundary_word_id: selectedCaption.end_word_id - 1,
                    })
                  }
                >
                  境界 ←
                </button>
                <button
                  disabled={!rightCaption}
                  onClick={() =>
                    rightCaption &&
                    applyCommand({
                      type: 'MoveBoundary',
                      left_id: selected,
                      right_id: rightCaption.id,
                      boundary_word_id: selectedCaption.end_word_id + 1,
                    })
                  }
                >
                  境界 →
                </button>
              </div>

              <nav className="nav-buttons">
                <button disabled={!leftCaption} onClick={() => leftCaption && seekToCaption(leftCaption)}>
                  ← 前の字幕
                </button>
                <button disabled={!rightCaption} onClick={() => rightCaption && seekToCaption(rightCaption)}>
                  次の字幕 →
                </button>
              </nav>
            </>
          ) : (
            <p>字幕を選択してください</p>
          )}
        </aside>
      </main>

      {/* Timeline Panel */}
      <section className="timelinePanel">
        <div className="toolbar">
          <button onClick={() => setZoom(z => Math.max(20, z / 1.5))}>−</button>
          <input
            type="range"
            min="20"
            max="300"
            value={zoom}
            onChange={e => setZoom(+e.target.value)}
          />
          <button onClick={() => setZoom(z => Math.min(300, z * 1.5))}>＋</button>
          <button
            onClick={() => {
              setZoom(Math.max(20, (timelineRef.current?.clientWidth || 900) / duration));
              setScroll(0);
            }}
          >
            全体表示
          </button>
          <span>
            {playhead.toFixed(2)}s / {duration.toFixed(2)}s
          </span>
        </div>

        <div
          ref={timelineRef}
          className="timeline"
          onScroll={e => setScroll(e.currentTarget.scrollLeft)}
        >
          <div className="track" style={{ width: duration * zoom }}>
            <div className="playhead" style={{ left: playhead * zoom }} />
            {visible.map(c => (
              <div
                key={c.id}
                className={`block ${c.id === selected ? 'selected' : ''}`}
                style={{
                  left: c.start * zoom,
                  width: Math.max(8, (c.end - c.start) * zoom),
                }}
                onClick={() => seekToCaption(c)}
                title={c.display_text}
              >
                <span className="block-label">{c.display_text}</span>
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}

createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <AppShell />
  </React.StrictMode>
);
