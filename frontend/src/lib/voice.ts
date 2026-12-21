/** Helpers for Orbit Voice mode: browser speech cleanup and spoken-text formatting. */

export type VoicePhase = 'idle' | 'listening' | 'thinking' | 'tool' | 'speaking'

export interface SpeechRecognitionLike {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((event: SpeechRecognitionEventLike) => void) | null
  onerror: ((event: { error: string }) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}

export interface SpeechRecognitionEventLike {
  resultIndex: number
  results: ArrayLike<{
    isFinal: boolean
    0: { transcript: string }
  }>
}

type SpeechCtor = new () => SpeechRecognitionLike

export function getSpeechRecognition(): SpeechCtor | null {
  if (typeof window === 'undefined') return null
  const win = window as unknown as {
    SpeechRecognition?: SpeechCtor
    webkitSpeechRecognition?: SpeechCtor
  }
  return win.SpeechRecognition || win.webkitSpeechRecognition || null
}

export function hasSpeechSynthesis(): boolean {
  return typeof window !== 'undefined' && 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined'
}

export function hasRichContent(markdown: string): boolean {
  if (!markdown) return false
  return /```|^\s*\|.+\|\s*$/m.test(markdown) || /https?:\/\/\S+/.test(markdown) || markdown.length > 420
}

/**
 * Convert a markdown assistant reply into natural, speakable prose.
 * Strips code fences, URLs, and formatting symbols, and appends a brief
 * note when written/visual details are better read on screen.
 */
export function toSpokenText(markdown: string, maxChars = 460): string {
  const hasCode = /```[\s\S]*?```/.test(markdown)
  const hasTable = /^\s*\|.+\|\s*$/m.test(markdown)

  let text = markdown
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/!\[([^\]]*)\]\([^)]+\)/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/https?:\/\/\S+/g, '')
    .replace(/^\s{0,3}#{1,6}\s+/gm, '')
    .replace(/^\s*\|[-:| ]+\|\s*$/gm, ' ')
    .replace(/\|/g, ', ')
    .replace(/^\s*[-*+]\s+/gm, '')
    .replace(/[*_~>#]/g, '')
    .replace(/\s+/g, ' ')
    .trim()

  const clipped = text.length > maxChars
  if (clipped) {
    const slice = text.slice(0, maxChars)
    const sentenceEnd = Math.max(slice.lastIndexOf('. '), slice.lastIndexOf('! '), slice.lastIndexOf('? '))
    text = sentenceEnd > maxChars * 0.45 ? slice.slice(0, sentenceEnd + 1) : slice.replace(/\s+\S*$/, '') + '…'
  }

  if (!text) {
    if (hasCode) return "I've written the code on screen for you."
    if (hasTable) return "I've displayed the table on screen for you."
    return ''
  }

  if (hasCode && !/on screen/i.test(text)) {
    return `${text} I've shown the code on screen.`
  }
  if ((clipped || hasTable) && !/on screen/i.test(text)) {
    return `${text} I've put the full written answer on screen.`
  }
  return text
}

export function pickPreferredVoice(voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | undefined {
  const english = voices.filter(v => /^en[-_]/i.test(v.lang))
  const pool = english.length ? english : voices
  return (
    pool.find(v => /natural|neural|aria|samantha|google us english|serena|daniel/i.test(v.name)) ??
    pool.find(v => v.default) ??
    pool[0]
  )
}
