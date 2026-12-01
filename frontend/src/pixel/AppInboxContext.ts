import { createContext, useContext } from "react";
import type { PhoneNotifications } from "../notifications/types";

type InboxContext = {
  dark: boolean;
  refraction: boolean;
  count: number;
  open: () => void;
  phone: PhoneNotifications;
  setDark: (value: boolean) => void;
  setRefraction: (value: boolean) => void;
};

// Keep the context outside the provider's lazy drawer dependency graph.
export const AppInboxContext = createContext<InboxContext | null>(null);

export function useAppInbox() {
  const context = useContext(AppInboxContext);
  if (!context) throw new Error("AppInboxProvider is missing.");
  return context;
}
