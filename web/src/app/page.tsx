import { Home } from "@/components/Home";
import { ITEMS, MORNING, PROFILE } from "@/lib/data";

export default function HomePage() {
  return <Home items={ITEMS} profile={PROFILE} morning={MORNING} />;
}
