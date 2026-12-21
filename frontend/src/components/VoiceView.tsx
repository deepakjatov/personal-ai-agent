import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ArrowUp,
  FileText,
  Mic,
  MicOff,
  Repeat,
  Square,
  Volume2,
  VolumeX,
} from 'lucide-react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { Workspace } from '../hooks/useWorkspace'
import { running } from '../lib/chat'
import {
  getSpeechRecognition,
  hasRichContent,
  hasSpeechSynthesis,
  pickPreferredVoice,
  toSpokenText,
  type SpeechRecognitionLike,
  type VoicePhase,
} from '../lib/voice'
import { PROVIDER_LABELS, type Turn } from '../lib/types'
import { DriveFileCard } from './DriveFiles'
import { EmailDraftCard } from './EmailDraftCard'
import { EmailCard } from './Emails'
import { FileCard } from './Files'
import { VoiceOrb } from './VoiceOrb'

interface Props {
  ws: Workspace
  model: string
  send: (text: string) => void
}

function activeToolLabel(turn?: Turn): string | null {
  if (!turn || !running(turn.status)) return null
  if (turn.mcpRun) return `Running ${turn.mcpRun.label}…`
  if (turn.driveSearch) return turn.driveSearch.mode === 'read' ? 'Reading Google Drive file…' : 'Searching Google Drive…'
  if (turn.emailSearch) return turn.emailSearch.mode === 'summarize' ? 'Summarizing Gmail…' : 'Searching Gmail…'
  if (turn.emailDraft) return 'Preparing email draft…'
  if (turn.search) return 'Searching Orbit Storage…'
  return null
}

function hasCards(turn?: Turn): boolean {
  if (!turn) return false
  return Boolean(
    turn.search?.files?.length ||
    turn.driveSearch?.files?.length ||
    turn.emailSearch?.emails?.length ||
    turn.emailDraft ||
    turn.mcpRun,
  )
}

export function VoiceView({ ws, model, send }: Props) {
  const [phase, setPhase] = useState<VoicePhase>('idle')
  const [transcript, setTranscript] = useState('')
  const [error, setError] = useState('')
  const [speakEnabled, setSpeakEnabled] = useState(true)
  const [handsFree, setHandsFree] = useState(true)
  const [showWritten, setShowWritten] = useState(false)
  const [typedPrompt, setTypedPrompt] = useState('')
  const [supportedStt, setSupportedStt] = useState(true)
  const [supportedTts, setSupportedTts] = useState(true)

  const levelRef = useRef(0)
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const audioCtxRef = useRef<AudioContext | null>(null)
  const meterRafRef = useRef(0)
  const restartTimerRef = useRef<number | null>(null)
  const transcriptRef = useRef('')
  const pausedRef = useRef(false)
  const autoStartedRef = useRef(false)
  const spokenTurnIdRef = useRef<string | null>(ws.current?.turns.at(-1)?.id ?? null)
  const handsFreeRef = useRef(handsFree)
  const speakEnabledRef = useRef(speakEnabled)
  const mountedRef = useRef(true)

  handsFreeRef.current = handsFree
  speakEnabledRef.current = speakEnabled

  const latestTurn = ws.current?.turns.filter(t => !t.superseded).at(-1)
  const toolLabel = activeToolLabel(latestTurn)
  const isBusy = !!ws.busyId

  useEffect(() => {
    setSupportedStt(!!getSpeechRecognition())
    setSupportedTts(hasSpeechSynthesis())
  }, [])

  const stopMeter = useCallback(() => {
    cancelAnimationFrame(meterRafRef.current)
    meterRafRef.current = 0
    levelRef.current = 0
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(t => t.stop())
      streamRef.current = null
    }
    if (audioCtxRef.current) {
      void audioCtxRef.current.close().catch(() => undefined)
      audioCtxRef.current = null
    }
  }, [])

  const clearRestartTimer = useCallback(() => {
    if (restartTimerRef.current !== null) {
      window.clearTimeout(restartTimerRef.current)
      restartTimerRef.current = null
    }
  }, [])

  const stopListening = useCallback(() => {
    clearRestartTimer()
    if (recognitionRef.current) {
      try { recognitionRef.current.onend = null; recognitionRef.current.abort() } catch { /* noop */ }
      recognitionRef.current = null
    }
    stopMeter()
  }, [clearRestartTimer, stopMeter])

  const stopSpeaking = useCallback(() => {
    if (hasSpeechSynthesis()) {
      try { window.speechSynthesis.cancel() } catch { /* noop */ }
    }
    stopMeter()
  }, [stopMeter])

  const startMeter = useCallback(async (onBargeIn?: () => void) => {
    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) return
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      })
      if (!mountedRef.current) {
        stream.getTracks().forEach(t => t.stop())
        return
      }
      streamRef.current = stream
      const AudioCtor = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext
      if (!AudioCtor) return
      const ctx = new AudioCtor()
      audioCtxRef.current = ctx
      const source = ctx.createMediaStreamSource(stream)
      const analyser = ctx.createAnalyser()
      analyser.fftSize = 256
      source.connect(analyser)
      const buffer = new Uint8Array(analyser.frequencyBinCount)

      const startedAt = performance.now()
      let loudSince: number | null = null
      let triggered = false

      const tick = (now: number) => {
        if (!streamRef.current) return
        analyser.getByteTimeDomainData(buffer)
        let sum = 0
        for (let i = 0; i < buffer.length; i++) {
          const v = (buffer[i] - 128) / 128
          sum += v * v
        }
        const rms = Math.sqrt(sum / buffer.length)
        levelRef.current = Math.min(1, rms * 3.8)

        if (onBargeIn && !triggered && now - startedAt > 450) {
          if (rms > 0.11) {
            if (loudSince === null) loudSince = now
            else if (now - loudSince >= 240) {
              triggered = true
              onBargeIn()
              return
            }
          } else {
            loudSince = null
          }
        }
        meterRafRef.current = requestAnimationFrame(tick)
      }
      meterRafRef.current = requestAnimationFrame(tick)
    } catch {
      // SpeechRecognition may still work without separate meter access.
    }
  }, [])

  const submitPrompt = useCallback((raw: string) => {
    const clean = raw.trim()
    if (!clean) return
    if (!model) {
      setError('Select or connect a model first to start talking.')
      setPhase('idle')
      return
    }
    stopListening()
    stopSpeaking()
    setError('')
    setTranscript(clean)
    transcriptRef.current = ''
    setPhase('thinking')
    send(clean)
  }, [model, send, stopListening, stopSpeaking])

  const startListening = useCallback(() => {
    clearRestartTimer()
    const SpeechCtor = getSpeechRecognition()
    if (!SpeechCtor) {
      setError('Voice recognition is not supported in this browser. Try Chrome or Edge, or type below.')
      return
    }
    if (!model) {
      setError('Connect a model provider first to use Voice mode.')
      return
    }
    pausedRef.current = false
    stopSpeaking()
    stopListening()
    setError('')
    setTranscript('')
    transcriptRef.current = ''
    setPhase('listening')

    const recognition = new SpeechCtor()
    recognition.lang = navigator.language || 'en-US'
    recognition.continuous = false
    recognition.interimResults = true

    let finalText = ''
    let fatalError = false
    recognition.onresult = event => {
      let interim = ''
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const chunk = event.results[i][0]?.transcript ?? ''
        if (event.results[i].isFinal) finalText += chunk + ' '
        else interim += chunk
      }
      const combined = (finalText + interim).trim()
      transcriptRef.current = combined
      setTranscript(combined)
    }
    recognition.onerror = event => {
      if (event.error === 'aborted' || event.error === 'no-speech') return
      fatalError = true
      if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
        pausedRef.current = true
        setError('Microphone access was blocked. Allow microphone permission and retry.')
      } else {
        setError(`Microphone error: ${event.error}`)
      }
    }
    recognition.onend = () => {
      recognitionRef.current = null
      stopMeter()
      const spoken = transcriptRef.current.trim()
      if (spoken && mountedRef.current) {
        submitPrompt(spoken)
      } else if (mountedRef.current && handsFreeRef.current && !pausedRef.current && !fatalError) {
        restartTimerRef.current = window.setTimeout(() => {
          if (mountedRef.current && handsFreeRef.current && !pausedRef.current) {
            startListening()
          }
        }, 350)
      } else if (mountedRef.current) {
        setPhase('idle')
      }
    }

    recognitionRef.current = recognition
    try {
      recognition.start()
      void startMeter()
    } catch {
      setError('Could not start the microphone. Check browser permissions.')
      setPhase('idle')
      stopMeter()
    }
  }, [clearRestartTimer, model, startMeter, stopListening, stopMeter, stopSpeaking, submitPrompt])

  const scheduleAutoListen = useCallback((delayMs = 300) => {
    clearRestartTimer()
    if (!handsFreeRef.current || pausedRef.current || !mountedRef.current) return
    restartTimerRef.current = window.setTimeout(() => {
      if (mountedRef.current && handsFreeRef.current && !pausedRef.current) {
        startListening()
      }
    }, delayMs)
  }, [clearRestartTimer, startListening])

  const speakReply = useCallback((turn: Turn) => {
    const rich = hasRichContent(turn.answer) || hasCards(turn)
    if (rich) setShowWritten(true)

    const spokenText = toSpokenText(turn.answer)
    if (!speakEnabledRef.current || !hasSpeechSynthesis() || !spokenText) {
      setPhase('idle')
      scheduleAutoListen(350)
      return
    }
    stopSpeaking()
    stopMeter()
    setPhase('speaking')
    const utter = new SpeechSynthesisUtterance(spokenText)
    const voices = window.speechSynthesis.getVoices()
    const preferred = pickPreferredVoice(voices)
    if (preferred) utter.voice = preferred
    utter.rate = 1.03
    utter.onend = () => {
      stopMeter()
      if (!mountedRef.current) return
      setPhase('idle')
      scheduleAutoListen(280)
    }
    utter.onerror = () => {
      stopMeter()
      if (!mountedRef.current) return
      setPhase('idle')
      scheduleAutoListen(400)
    }
    window.speechSynthesis.speak(utter)
    if (handsFreeRef.current && !pausedRef.current && getSpeechRecognition()) {
      void startMeter(() => {
        if (!mountedRef.current || pausedRef.current) return
        stopSpeaking()
        stopMeter()
        startListening()
      })
    }
  }, [scheduleAutoListen, startListening, startMeter, stopMeter, stopSpeaking])

  // Auto-start hands-free listening as soon as Voice mode opens with a ready model.
  useEffect(() => {
    if (autoStartedRef.current || !model || !supportedStt || !handsFree || isBusy) return
    autoStartedRef.current = true
    pausedRef.current = false
    scheduleAutoListen(180)
  }, [model, supportedStt, handsFree, isBusy, scheduleAutoListen])

  // Sync orb phase with live agent run & speak finished responses once.
  useEffect(() => {
    if (!latestTurn) return
    if (running(latestTurn.status)) {
      setPhase(toolLabel ? 'tool' : 'thinking')
      return
    }
    if (latestTurn.status === 'error' && latestTurn.id !== spokenTurnIdRef.current) {
      spokenTurnIdRef.current = latestTurn.id
      setError(latestTurn.error || 'Something went wrong.')
      setPhase('idle')
      return
    }
    if (latestTurn.status === 'done' && latestTurn.id !== spokenTurnIdRef.current) {
      spokenTurnIdRef.current = latestTurn.id
      speakReply(latestTurn)
    }
  }, [latestTurn, toolLabel, speakReply])

  // Cleanup microphone, speech recognition, and TTS on unmount.
  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      stopListening()
      stopSpeaking()
    }
  }, [stopListening, stopSpeaking])

  function handleOrbClick() {
    if (phase === 'listening') {
      const pending = transcriptRef.current.trim()
      if (pending) {
        if (recognitionRef.current) {
          try { recognitionRef.current.stop() } catch { submitPrompt(pending) }
        } else {
          submitPrompt(pending)
        }
      } else {
        pausedRef.current = true
        stopListening()
        setPhase('idle')
      }
      return
    }
    if (phase === 'speaking') {
      stopSpeaking()
      setPhase('idle')
      if (handsFreeRef.current && !pausedRef.current) {
        scheduleAutoListen(200)
      }
      return
    }
    if (phase === 'thinking' || phase === 'tool') {
      pausedRef.current = true
      ws.stop()
      setPhase('idle')
      return
    }
    pausedRef.current = false
    startListening()
  }

  const orbLabel =
    phase === 'listening' ? 'Stop listening and send'
      : phase === 'speaking' ? 'Stop speaking'
        : phase === 'thinking' || phase === 'tool' ? 'Stop generating'
          : 'Tap to speak to Orbit'

  const statusHeading =
    phase === 'listening' ? 'Listening…'
      : phase === 'tool' ? (toolLabel || 'Using tool…')
        : phase === 'thinking' ? 'Thinking…'
          : phase === 'speaking' ? 'Speaking…'
            : model ? 'Tap the orb to talk' : 'Connect a model to start'

  const answerPreview = latestTurn?.answer
    ? toSpokenText(latestTurn.answer, 220)
    : ''

  return <div className="voice-view">
    <div className="voice-stage">
      <div className="voice-provider-pill">
        <i className={'dot ' + (model ? 'online' : 'offline')} />
        <span>{PROVIDER_LABELS[ws.settings.provider]}{model ? ` · ${model}` : ''}</span>
      </div>

      <VoiceOrb
        phase={phase}
        levelRef={levelRef}
        light={ws.settings.theme === 'light'}
        onClick={handleOrbClick}
        label={orbLabel}
      />

      <div className="voice-caption" aria-live="polite">
        <h2>{statusHeading}</h2>
        {phase === 'listening' && (
          <p className="voice-transcript">{transcript || 'Say a question or ask me to check email, Drive, files, or MCP tools…'}</p>
        )}
        {phase === 'speaking' && (
          <p className="voice-transcript">{answerPreview || 'Speak to interrupt…'}</p>
        )}
        {phase === 'idle' && transcript && !answerPreview && (
          <p className="voice-transcript">{transcript}</p>
        )}
        {phase === 'idle' && answerPreview && (
          <p className="voice-transcript muted">{answerPreview}</p>
        )}
        {error && <p className="danger voice-error" role="alert">{error}</p>}
        {!supportedStt && !error && (
          <small className="voice-hint">Speech input requires Chrome or Edge — you can still type below and hear Orbit speak back.</small>
        )}
      </div>

      <div className="voice-controls">
        <button
          type="button"
          className={'voice-ctrl-btn primary-mic' + (phase === 'listening' ? ' active' : '')}
          onClick={handleOrbClick}
          disabled={!model && phase === 'idle'}
          title={orbLabel}
          aria-label={orbLabel}
        >
          {phase === 'thinking' || phase === 'tool' ? <Square size={18} fill="currentColor" />
            : phase === 'speaking' ? <VolumeX size={20} />
              : phase === 'listening' ? <MicOff size={20} />
                : <Mic size={20} />}
        </button>

        <button
          type="button"
          className={'voice-ctrl-btn' + (handsFree ? ' toggled' : '')}
          onClick={() => setHandsFree(v => {
            const next = !v
            if (next) {
              pausedRef.current = false
              if (phase === 'idle' && model && !isBusy) startListening()
            } else {
              clearRestartTimer()
            }
            return next
          })}
          aria-pressed={handsFree}
          title="Hands-free continuous conversation"
        >
          <Repeat size={16} /><span>Hands-free</span>
        </button>

        <button
          type="button"
          className={'voice-ctrl-btn' + (speakEnabled ? ' toggled' : '')}
          disabled={!supportedTts}
          onClick={() => {
            if (speakEnabled) stopSpeaking()
            setSpeakEnabled(v => !v)
          }}
          aria-pressed={speakEnabled}
          title="Toggle spoken replies"
        >
          {speakEnabled ? <Volume2 size={16} /> : <VolumeX size={16} />}
          <span>{speakEnabled ? 'Voice on' : 'Muted'}</span>
        </button>

        <button
          type="button"
          className={'voice-ctrl-btn' + (showWritten ? ' toggled' : '')}
          onClick={() => setShowWritten(v => !v)}
          aria-pressed={showWritten}
          title="Show written response and tool cards"
        >
          <FileText size={16} /><span>Written</span>
        </button>
      </div>

      <form
        className="voice-text-form"
        onSubmit={e => {
          e.preventDefault()
          const text = typedPrompt.trim()
          if (!text || isBusy) return
          setTypedPrompt('')
          submitPrompt(text)
        }}
      >
        <input
          type="text"
          aria-label="Type a message in voice mode"
          placeholder="Or type here — Orbit will respond by voice & text…"
          value={typedPrompt}
          disabled={isBusy}
          onChange={e => setTypedPrompt(e.target.value)}
        />
        <button type="submit" className="send" aria-label="Send message" disabled={!typedPrompt.trim() || isBusy || !model}>
          <ArrowUp size={18} />
        </button>
      </form>
    </div>

    {showWritten && latestTurn && (
      <section className="voice-written" aria-label="Written response">
        <div className="voice-written-q">
          <small>You said</small>
          <p>{latestTurn.question}</p>
        </div>
        {latestTurn.answer && (
          <div className="markdown">
            <Markdown remarkPlugins={[remarkGfm]} components={{
              a: props => <a {...props} target="_blank" rel="noreferrer noopener" />,
              img: props => <span>{props.alt || 'Image'}</span>,
            }}>{latestTurn.answer}</Markdown>
          </div>
        )}
        {!!latestTurn.search?.files?.length && <div className="answer-files">
          {latestTurn.search.files.map(f => <FileCard key={f.name} file={f} />)}
        </div>}
        {!!latestTurn.driveSearch?.files?.length && <div className="answer-files">
          {latestTurn.driveSearch.files.map(f => <DriveFileCard key={f.id} file={f} />)}
        </div>}
        {!!latestTurn.emailSearch?.emails?.length && <div className="answer-files">
          {latestTurn.emailSearch.emails.map(e => (
            <EmailCard key={e.id} email={e} settings={{ provider: ws.settings.provider, endpoint: ws.settings.endpoint, model, options: ws.settings.options }} />
          ))}
        </div>}
        {latestTurn.emailDraft && <div className="answer-files">
          <EmailDraftCard draft={latestTurn.emailDraft} onChange={next => ws.updateDraft(latestTurn.id, next)} />
        </div>}
      </section>
    )}
  </div>
}
