import type { ReactNode } from "react";

const FADE_RIGHT =
  "md:[mask-image:linear-gradient(to_right,transparent,black_42%),linear-gradient(to_bottom,black_66%,transparent)] md:[mask-composite:intersect]";

/**
 * 화면 위쪽. 맥은 왼쪽 글, 오른쪽 안개 그림. 휴대폰은 제목 아래에 그림이 따로 놓여 글과 겹치지 않는다.
 * 그림은 꾸밈이라 대체 글을 비운다. wide 는 맥에서 그림이 차지하는 너비다.
 */
export function Hero(props: {
  title: ReactNode;
  lead?: ReactNode;
  image: string;
  phoneImage?: string;
  tall?: boolean;
  wide?: string;
  children?: ReactNode;
}) {
  return (
    <section className={`relative overflow-hidden ${props.tall ? "md:min-h-[720px]" : "md:min-h-[480px]"}`}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={`/img/${props.image}.webp`}
        alt=""
        className={`absolute right-0 top-0 hidden h-full object-cover object-left opacity-90 md:block ${props.wide ?? "md:w-[78%]"} ${FADE_RIGHT}`}
      />
      <div className="relative px-6 pt-8 md:px-14 md:pt-[172px]">
        <h1 className="text-[34px] font-semibold leading-tight tracking-tight md:text-[54px] md:leading-[1.13]">
          {props.title}
        </h1>
        {props.lead && <p className="mt-2 text-sub md:text-[17px]">{props.lead}</p>}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={`/img/${props.phoneImage ?? props.image}.webp`}
          alt=""
          className={`-mx-6 -mb-6 block w-[calc(100%+48px)] max-w-none object-cover [mask-image:linear-gradient(to_bottom,transparent,black_22%,black_72%,transparent)] md:hidden ${props.phoneImage ? "h-[300px] object-[50%_72%]" : "h-[220px]"}`}
        />
        <div className="relative">{props.children}</div>
      </div>
    </section>
  );
}
