import { Picks } from "@/components/Picks";
import { MORNING, PICKS } from "@/lib/data";

export default function PicksPage() {
  return <Picks picks={PICKS} morning={MORNING} />;
}
