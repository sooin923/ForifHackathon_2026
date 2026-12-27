import { useEffect, useState } from 'react';

import { ThemedText } from '@/components/themed-text';
import { API_URL } from '@/constants/api';

export function ServerStatus() {
  const [status, setStatus] = useState('확인 중');

  useEffect(() => {
    fetch(`${API_URL}/health`)
      .then((res) => setStatus(res.ok ? '연결됨' : `오류 ${res.status}`))
      .catch(() => setStatus('연결 실패'));
  }, []);

  return (
    <ThemedText type="small" themeColor="textSecondary">
      서버 {status} ({API_URL})
    </ThemedText>
  );
}
