import { Text, View } from 'react-native';
import { Action, Heading, palette, Status, ui } from '@/components/primitives';
import type { Analysis } from '@/lib/api';

const LABEL = { running: '분석 중…', ready: '확인 필요', failed: '분석 실패' } as const;

export function AnalysisList({ analyses, error, busy, onOpen, onRetry, onDelete }: {
  analyses: Analysis[]; error: string; busy: boolean;
  onOpen: (id: number) => void; onRetry: (id: number) => void; onDelete: (id: number) => void;
}) {
  if (!analyses.length && !error) return null;
  return <View style={ui.section}>
    <Heading>AI 분석</Heading>
    {analyses.some(a => a.status === 'running') ? <Text style={ui.muted}>앱을 꺼도 서버에서 계속 분석합니다.</Text> : null}
    <Status error={error} />
    {analyses.map(a => {
      const name = a.title || a.preview;
      return <View key={a.id} style={ui.line}>
        <Text numberOfLines={2} style={ui.text}>{name}</Text>
        <Text style={[ui.muted, a.status === 'failed' && { color: palette.error }]}>{LABEL[a.status]}{a.error ? ` · ${a.error}` : ''}</Text>
        <View style={ui.wrap}>
          {a.status === 'ready' ? <Action primary label="이어서 수정" accessibilityLabel={`${name} 이어서 수정`} disabled={busy} onPress={() => onOpen(a.id)} /> : null}
          {a.status === 'failed' ? <Action label="다시 시도" accessibilityLabel={`${name} 다시 시도`} disabled={busy} onPress={() => onRetry(a.id)} /> : null}
          <Action label={a.status === 'running' ? '취소' : '삭제'} accessibilityLabel={`${name} ${a.status === 'running' ? '취소' : '삭제'}`} disabled={busy} onPress={() => onDelete(a.id)} />
        </View>
      </View>;
    })}
  </View>;
}
