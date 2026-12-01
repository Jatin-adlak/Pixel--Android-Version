import type { PixelNotification } from "./Notifications";
import type { Tab } from "./data";

export type InboxDestination = {
  type?: "publication" | "comment" | "spotlight" | "gallery" | "face_search" | "profile";
  id?: string;
  publication_id?: string;
  event_id?: string;
  username?: string;
  status: "available" | "unavailable" | "expired";
  action?: "view_matches" | "try_again";
  message?: string;
};

const labels: Record<string, string> = {
  announcement: "Spotlight",
  post: "Post",
  moment: "Moment",
  gallery: "Gallery",
  follow_accepted: "Follow",
  comment_like: "Comment like",
  comment_reply: "Comment reply",
  face_matches: "Photo search",
  face_no_matches: "Photo search",
  face_failed: "Photo search",
  face_timeout: "Photo search",
  reminder: "Reminder",
};

export type InboxItem = {
  id: string;
  kind: string;
  title: string;
  body: string;
  created_at: string;
  read_at: string | null;
  pending_request: boolean;
};

export type InboxPage = {
  results: InboxItem[];
  unread_count: number;
  next: string | null;
};

export function displayNotice(item: InboxItem): PixelNotification {
  return {
    id: item.id,
    kind: item.kind.startsWith("comment_") ? "reply" : "event",
    categoryLabel: labels[item.kind] ?? "PIXEL",
    title: item.title,
    body: item.body,
    createdAt: Date.parse(item.created_at),
    read: Boolean(item.read_at),
    target: 0,
  };
}

export function destinationTab(destination: InboxDestination): Tab {
  if (destination.type === "spotlight") return "Spotlight";
  if (destination.type === "gallery" || destination.type === "face_search") return "Gallery";
  return "Home";
}
