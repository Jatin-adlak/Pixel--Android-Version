import { router, usePathname } from "expo-router";
import { createContext, useContext, useEffect, useState } from "react";
import { onHomeNavigation } from "./homeNavigation";
import type { ReactNode } from "react";
import type { Tab } from "./data";
import type { InboxDestination } from "./inboxNotifications";

type Navigation = {
  tab: Tab;
  version: number;
  destination: InboxDestination | null;
  navigate: (tab: Tab, destination?: InboxDestination) => void;
};
const Context = createContext<Navigation | null>(null);
export function useAppNavigation() {
  const value = useContext(Context);
  if (!value) throw new Error("AppNavigationProvider is missing.");
  return value;
}
export default function AppNavigationProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [tab, setTab] = useState<Tab>("Home");
  const [version, setVersion] = useState(0);
  const [destination, setDestination] = useState<InboxDestination | null>(null);
  const path = usePathname();
  useEffect(
    () =>
      onHomeNavigation(() => {
        setTab("Home");
        setDestination(null);
        setVersion((old) => old + 1);
        if (path !== "/") router.replace("/");
      }),
    [path],
  );
  return (
    <Context.Provider
      value={{
        tab,
        version,
        destination,
        navigate: (next, target) => {
          setTab(next);
          setDestination(target ?? null);
          setVersion((old) => old + 1);
          if (path !== "/") router.replace("/");
        },
      }}
    >
      {children}
    </Context.Provider>
  );
}
