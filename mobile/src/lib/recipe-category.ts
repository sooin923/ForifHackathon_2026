// 공공 데이터 두 곳의 분류 이름이 달라서 화면에 보여줄 6개로 묶는다.
export const CATEGORIES = ['밥·면', '국·찌개', '반찬', '일품요리', '후식·간식', '기타'] as const;
export type Category = (typeof CATEGORIES)[number];

const GROUPS: Record<Exclude<Category, '기타'>, string[]> = {
  '밥·면': ['밥', '만두/면류'],
  '국·찌개': ['국', '국&찌개', '찌개/전골/스튜'],
  '반찬': ['반찬', '나물/생채/샐러드', '밑반찬/김치', '볶음', '구이', '찜', '부침', '튀김/커틀릿', '조림'],
  '일품요리': ['일품', '양식', '그라탕/리조또', '샌드위치/햄버거', '피자'],
  '후식·간식': ['후식', '도시락/간식', '떡/한과', '빵/과자', '음료'],
};

export function categoryOf(raw?: string | null): Category {
  const found = Object.entries(GROUPS).find(([, names]) => names.includes(raw ?? ''));
  return (found?.[0] as Category | undefined) ?? '기타';
}
