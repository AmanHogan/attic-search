import { redirect } from "next/navigation";

/** Old address for a new chat; the home page is a new chat now. */
export default function ChatIndex() {
  redirect("/");
}
