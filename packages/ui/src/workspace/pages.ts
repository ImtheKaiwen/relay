import { Activity, CarFront, ListTodo, type LucideIcon, MessagesSquare, Settings } from "lucide-react";

/*
 * The navigation registry shared by the desktop app and the web demo. Adding a page means: add its
 * id here with a definition, then give each app content for it (TypeScript requires both, because
 * the content maps are `Record<PageId, ...>`). Nothing else in the layout changes.
 */
export const PAGE_IDS = ["garage", "tasks", "conversations", "activity", "settings"] as const;
export type PageId = (typeof PAGE_IDS)[number];

export interface PageDefinition {
  title: string;
  icon: LucideIcon;
  /** Where it sits in the sidebar. */
  placement: "main" | "footer";
  /**
   * Stay mounted (hidden) while another page is shown. Such a page must pause its own rendering
   * when `useWorkspaceActive()` is false - this is the boundary the 3D scene will use.
   */
  keepAlive: boolean;
  /** Whether the live transcript panel can be opened beside it. */
  transcriptPanel: boolean;
}

export const PAGES: Record<PageId, PageDefinition> = {
  garage: { title: "Garaj", icon: CarFront, placement: "main", keepAlive: true, transcriptPanel: true },
  tasks: { title: "Görevler", icon: ListTodo, placement: "main", keepAlive: false, transcriptPanel: true },
  // The page IS the transcript; a second copy beside it would only repeat it.
  conversations: { title: "Konuşmalar", icon: MessagesSquare, placement: "main", keepAlive: false, transcriptPanel: false },
  activity: { title: "Etkinlik", icon: Activity, placement: "main", keepAlive: false, transcriptPanel: true },
  settings: { title: "Ayarlar", icon: Settings, placement: "footer", keepAlive: false, transcriptPanel: true },
};
