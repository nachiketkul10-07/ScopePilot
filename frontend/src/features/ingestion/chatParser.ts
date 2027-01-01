export interface ParsedImport {
  sourceType: 'whatsapp' | 'email' | 'markdown' | 'text';
  fileName: string;
  cleanedText: string;
  speakers: string[];
  messageCount: number;
  suggestedTitle?: string;
  suggestedClient?: string;
  summary: string;
}

// WhatsApp formats:
// 1) [12/04/26, 10:15:22 AM] Priya: Hi, I need a cake website
// 2) 12/04/2026, 10:15 am - Priya: Hi, I need a cake website
const WHATSAPP_BRACKET_RE = /^\[(\d{1,2}\/\d{1,2}\/\d{2,4}),?\s+([\d:]+(?:\s?[APMapm]{2})?)\]\s+([^:]+):\s*(.*)$/;
const WHATSAPP_DASH_RE = /^(\d{1,2}\/\d{1,2}\/\d{2,4}),?\s+([\d:]+(?:\s?[APMapm]{2})?)\s*[-–]\s*([^:]+):\s*(.*)$/;
const SYSTEM_SKIP_RE = /(end-to-end encrypted|created group|added |left|changed the subject|omitted)/i;

function parseWhatsApp(raw: string, fileName: string): ParsedImport | null {
  const lines = raw.replace(/\r\n/g, '\n').split('\n');
  const messages: { date: string; time: string; speaker: string; text: string }[] = [];

  for (const line of lines) {
    const trimmed = line.replace(/^\u200e/, '').trim();
    if (!trimmed) continue;
    const match = trimmed.match(WHATSAPP_BRACKET_RE) || trimmed.match(WHATSAPP_DASH_RE);
    if (match) {
      const [, date, time, rawSpeaker, body] = match;
      const speaker = rawSpeaker.trim();
      if (SYSTEM_SKIP_RE.test(body)) continue;
      messages.push({ date, time: time.trim(), speaker, text: body.trim() });
    } else if (messages.length > 0 && !SYSTEM_SKIP_RE.test(trimmed)) {
      messages[messages.length - 1].text += `\n${trimmed}`;
    }
  }

  if (messages.length < 2) return null;
  const speakers = Array.from(new Set(messages.map((m) => m.speaker)));
  const cleanedText = messages
    .map((m) => `[${m.date} ${m.time}] ${m.speaker}: ${m.text}`)
    .join('\n');

  return {
    sourceType: 'whatsapp',
    fileName,
    cleanedText,
    speakers,
    messageCount: messages.length,
    suggestedClient: speakers[0],
    suggestedTitle: `WhatsApp thread — ${speakers.slice(0, 2).join(' & ')}`,
    summary: `Parsed ${messages.length} WhatsApp messages from ${speakers.length} participant(s): ${speakers.join(', ')}.`,
  };
}

function parseEmail(raw: string, fileName: string): ParsedImport {
  const normalized = raw.replace(/\r\n/g, '\n');
  const splitIdx = normalized.indexOf('\n\n');
  let headerBlock = '';
  let body = normalized;
  if (splitIdx !== -1 && /^(From|To|Subject|Date|MIME-Version|Received):/im.test(normalized.slice(0, splitIdx))) {
    headerBlock = normalized.slice(0, splitIdx);
    body = normalized.slice(splitIdx + 2);
  }

  const subjectMatch = headerBlock.match(/^Subject:\s*(.+)$/im);
  const fromMatch = headerBlock.match(/^From:\s*(.+)$/im);
  const dateMatch = headerBlock.match(/^Date:\s*(.+)$/im);
  const fromRaw = fromMatch?.[1]?.trim() || '';
  const senderName = fromRaw.replace(/<[^>]+>/g, '').replace(/["']/g, '').trim();

  // Strip quoted multipart boundaries lightly if plain text exists
  const cleanBody = body
    .replace(/--[A-Za-z0-9._-]+--\s*$/gm, '')
    .replace(/^Content-[A-Za-z-]+:.*$/gm, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim();

  const headerPrefix = [
    senderName ? `From: ${senderName}` : '',
    dateMatch?.[1] ? `Date: ${dateMatch[1].trim()}` : '',
    subjectMatch?.[1] ? `Subject: ${subjectMatch[1].trim()}` : '',
  ]
    .filter(Boolean)
    .join('\n');

  const combined = headerPrefix ? `${headerPrefix}\n\n${cleanBody}` : cleanBody;

  return {
    sourceType: 'email',
    fileName,
    cleanedText: combined.slice(0, 20000),
    speakers: senderName ? [senderName] : [],
    messageCount: 1,
    suggestedClient: senderName || undefined,
    suggestedTitle: subjectMatch?.[1]?.trim() || undefined,
    summary: `Imported email "${subjectMatch?.[1]?.trim() || fileName}"${senderName ? ` from ${senderName}` : ''}.`,
  };
}

export function parseImportedFile(raw: string, fileName: string): ParsedImport {
  const lower = fileName.toLowerCase();
  const normalized = raw.replace(/\r\n/g, '\n').trim();

  if (lower.endsWith('.eml')) {
    return parseEmail(normalized, fileName);
  }

  const wa = parseWhatsApp(normalized, fileName);
  if (wa) return wa;

  if (lower.endsWith('.md')) {
    const titleMatch = normalized.match(/^#\s+(.+)$/m);
    const cleanedText = normalized.slice(0, 20000);
    return {
      sourceType: 'markdown',
      fileName,
      cleanedText,
      speakers: [],
      messageCount: cleanedText.split(/\n{2,}/).filter(Boolean).length,
      suggestedTitle: titleMatch?.[1]?.trim(),
      summary: `Imported Markdown notes from ${fileName} (${cleanedText.length.toLocaleString()} chars).`,
    };
  }

  const cleanedText = normalized.slice(0, 20000);
  return {
    sourceType: 'text',
    fileName,
    cleanedText,
    speakers: [],
    messageCount: cleanedText.split(/\n{2,}/).filter(Boolean).length,
    summary: `Imported ${fileName} verbatim (${cleanedText.length.toLocaleString()} chars).`,
  };
}
