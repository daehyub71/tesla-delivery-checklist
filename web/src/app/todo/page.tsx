import { Todo } from "@/components/Todo";
import { ITEMS, PROFILE } from "@/lib/data";

export default function TodoPage() {
  return <Todo items={ITEMS} profile={PROFILE} />;
}
