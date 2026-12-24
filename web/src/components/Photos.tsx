import type { Photo } from "@/lib/types";

/** 실제 사진 묶음. 누르면 원래 크기로 열린다. 잘리면 안 되므로 여백을 두고 전체를 보인다. */
export function Photos({ photos }: { photos: Photo[] }) {
  return (
    <ul aria-label="실제 사진" className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
      {photos.map((p) => (
        <li key={p.image}>
          <a href={`/item/${p.image}`} target="_blank" rel="noreferrer" className="block">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={`/item/${p.image}`} alt={p.caption} loading="lazy" className="aspect-[4/3] w-full rounded bg-soft object-contain" />
          </a>
          <p className="mt-2 text-sm">{p.caption}</p>
          <a href={p.source.url} target="_blank" rel="noreferrer" className="inline-flex min-h-11 items-center text-xs text-sub underline underline-offset-4">
            {p.source.name}
          </a>
        </li>
      ))}
    </ul>
  );
}
