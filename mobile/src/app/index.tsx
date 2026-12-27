import { ScreenStub } from '@/components/screen-stub';
import { ServerStatus } from '@/components/server-status';

export default function FridgeScreen() {
  return (
    <ScreenStub title="냉장고">
      <ServerStatus />
    </ScreenStub>
  );
}
