import { notFound } from "next/navigation";
import { ItemDetail } from "@/components/ItemDetail";
import { ITEMS, PROFILE } from "@/lib/data";

export const dynamicParams = false;

export function generateStaticParams() {
  return ITEMS.map((item) => ({ id: item.id }));
}

export default async function ItemPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const item = ITEMS.find((i) => i.id === id);
  if (!item) notFound();
  return <ItemDetail item={item} profile={PROFILE} />;
}
