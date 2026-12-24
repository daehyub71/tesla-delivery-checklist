/** 자료 폴더의 그림 한 장. 옆에 제목이 있으므로 화면 낭독기는 건너뛴다. */
export function Picture({ name, className, eager = false }: { name: string; className: string; eager?: boolean }) {
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={`/item/${name}`} alt="" loading={eager ? "eager" : "lazy"} className={`bg-soft object-cover ${className}`} />
  );
}
