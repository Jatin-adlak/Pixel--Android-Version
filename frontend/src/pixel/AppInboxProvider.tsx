import { useCallback, useEffect, useRef, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { readAppearance, writeAppearance } from "./appearanceStorage";
import type { ReactNode } from "react";
import { useAuth } from "../auth/AuthProvider";
import { ApiError, api } from "../auth/api";
import usePhoneNotifications from "../notifications/usePhoneNotifications";
import FollowRequestInbox, {
  useFollowRequests,
} from "../community/FollowRequestInbox";
import NotificationDrawer from "./NotificationDrawerReady";
import InboxEmptyState from "./InboxEmptyState";
import { ContentSkeleton } from "./loading/Loading";
import { AppInboxContext } from "./AppInboxContext";
import { useAppNavigation } from "./AppNavigation";
import { palette } from "./data";
import { displayNotice, destinationTab } from "./inboxNotifications";
import type { InboxDestination, InboxItem, InboxPage } from "./inboxNotifications";

const filters = [
  { key: "follow_requests", label: "Follow requests", empty: "", icon: "user-plus" },
  { key: "announcements", label: "Announcements", empty: "No new announcements", icon: "bell" },
  { key: "interactions", label: "Interactions", empty: "No interactions yet", icon: "message-circle" },
] as const;
type InboxFilter = (typeof filters)[number];

export default function AppInboxProvider({
  children,
}: {
  children: ReactNode;
}) {
  const { user } = useAuth();
  return <AccountInbox key={user?.id || "guest"}>{children}</AccountInbox>;
}
function AccountInbox({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const ready = Boolean(user?.email_verified && user.profile_completed);
  const { navigate } = useAppNavigation();
  const [dark, setDark] = useState(true);
  const [refraction, setRefraction] = useState(true);
  const [visible, setVisible] = useState(false);
  const [filter, setFilter] = useState<InboxFilter>(filters[1]);
  const currentFilter = useRef(filter);
  const [items, setItems] = useState<InboxItem[]>([]);
  const [next, setNext] = useState<string | null>(null);
  const [unread, setUnread] = useState(0);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const pending = useRef<AbortController | null>(null);
  const updating = useRef(false);
  const load = useCallback(async (cursor?: string) => {
    if (!ready) return;
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    try {
      const page = await api<InboxPage>(
        cursor
          ? "/notifications/" + (cursor.match(/\?.*$/)?.[0] ?? "")
          : `/notifications/?category=${currentFilter.current.key}`,
        { signal: controller.signal },
      );
      if (controller.signal.aborted) return;
      setItems((previous) => cursor ? [...previous, ...page.results] : page.results);
      setUnread(page.unread_count);
      setNext(page.next);
    } catch {
      if (!controller.signal.aborted) setError("Couldn’t load your inbox. Try again.");
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [ready]);
  const requests = useFollowRequests(load);
  const selectFilter = (selection: InboxFilter) => {
    if (selection.key === currentFilter.current.key) return;
    currentFilter.current = selection;
    setFilter(selection);
    setItems([]);
    setNext(null);
    setError("");
    setLoading(true);
    void load();
  };
  useEffect(() => {
    void Promise.resolve().then(() => load());
    return () => pending.current?.abort();
  }, [load]);
  const changeInbox = async (path: string, method: string, fromPhone = false) => {
    if (updating.current) return;
    updating.current = true;
    setError("");
    try {
      const result = await api<InboxItem & { destination?: InboxDestination }>(path, { method });
      const destination = result.destination;
      if (result.pending_request && destination?.status === "available") {
        selectFilter(filters[0]);
        setVisible(true);
        void requests.refresh();
      } else if (destination?.status === "unavailable") {
        if (fromPhone) setVisible(true);
        setError(destination.message ?? "This update is no longer available.");
      } else if (destination) {
        setVisible(false);
        navigate(destinationTab(destination), destination);
      }
      await load();
    } catch (failure) {
      if (fromPhone) setVisible(true);
      setError(failure instanceof ApiError && failure.status === 404
        ? "This update is no longer available."
        : "Couldn’t update your inbox. Try again.");
    } finally {
      updating.current = false;
    }
  };
  const phone = usePhoneNotifications({
    eligible: ready && Boolean(user?.push_eligible),
    onOpen: (id) => void changeInbox(`/notifications/${id}/`, "PATCH", true),
    onReceive: () => {
      void load();
      void requests.refresh();
    },
  });
  useEffect(() => {
    let active = true;
    void readAppearance().then((value) => {
      if (active && value) {
        setDark(value.dark);
        setRefraction(value.refraction);
      }
    });
    return () => {
      active = false;
    };
  }, []);
  const changeDark = (value: boolean) => {
    setDark(value);
    void writeAppearance({ dark: value, refraction });
  };
  const changeRefraction = (value: boolean) => {
    setRefraction(value);
    void writeAppearance({ dark, refraction: value });
  };
  const theme = dark ? palette.dark : palette.light;
  return (
    <AppInboxContext.Provider
      value={{
        dark,
        refraction,
        setDark: changeDark,
        setRefraction: changeRefraction,
        count: unread,
        phone,
        open: () => {
          setError("");
          void load();
          void requests.refresh();
          setVisible(true);
        },
      }}
    >
      {children}
      {visible && (
        <NotificationDrawer
          dark={dark}
          refraction={refraction}
          setDark={changeDark}
          setRefraction={changeRefraction}
          items={items.filter((item) => !item.pending_request).map(displayNotice)}
          onClose={() => setVisible(false)}
          onOpen={(item) => void changeInbox(`/notifications/${item.id}/`, "PATCH")}
          onDelete={(id) => void changeInbox(`/notifications/${id}/`, "DELETE")}
          onMarkAllRead={() => void changeInbox("/notifications/read-all/", "POST")}
          requestContent={filter.key === "follow_requests" ? (
            <FollowRequestInbox inbox={requests} dark={dark} />
          ) : undefined}
          requestCount={requests.count}
          unreadCount={unread}
          filters={
            <View
              accessibilityRole="tablist"
              accessibilityLabel="Inbox filters"
              style={[styles.filters, { backgroundColor: theme.surface, borderColor: theme.line }]}
            >
              {filters.map((selection) => {
                const selected = filter.key === selection.key;
                const pendingCount = selection.key === "follow_requests" ? requests.count : 0;
                return (
                  <Pressable
                    key={selection.key}
                    accessibilityRole="tab"
                    accessibilityLabel={pendingCount ? `${selection.label}, ${pendingCount} pending` : selection.label}
                    accessibilityState={{ selected }}
                    onPress={() => selectFilter(selection)}
                    style={({ pressed }) => [
                      styles.filter,
                      { backgroundColor: selected ? palette.blue : pressed ? theme.background : "transparent" },
                    ]}
                  >
                    <Text style={[styles.filterLabel, { color: selected ? "#FFFFFF" : theme.text }]}>
                      {selection.label}
                    </Text>
                    {pendingCount > 0 && <View style={[styles.pendingDot, { backgroundColor: selected ? "#FFFFFF" : palette.blue }]} />}
                  </Pressable>
                );
              })}
            </View>
          }
          inboxStatus={
            <View style={{ gap: 8 }}>
              {!loading && !error && !items.length && !!filter.empty && (
                <InboxEmptyState dark={dark} icon={filter.icon} label={filter.empty} />
              )}
              {loading && filter.key !== "follow_requests" && <ContentSkeleton dark={dark} />}
              {!!error && <Text accessibilityRole="alert" style={{ color: theme.text }}>{error}</Text>}
              {(error || (next && filter.key !== "follow_requests")) && (
                <Pressable accessibilityRole="button" onPress={() => {
                  setError("");
                  void load(error ? undefined : next ?? undefined);
                }}>
                  <Text style={{ color: palette.blue }}>{error ? "Reload inbox" : "Load more updates"}</Text>
                </Pressable>
              )}
            </View>
          }
        />
      )}
    </AppInboxContext.Provider>
  );
}

const styles = StyleSheet.create({
  filters: {
    flexDirection: "row",
    gap: 3,
    marginHorizontal: 18,
    marginBottom: 10,
    borderRadius: 16,
    borderWidth: 1,
    padding: 3,
  },
  filter: {
    flex: 1,
    minWidth: 0,
    minHeight: 44,
    justifyContent: "center",
    alignItems: "center",
    paddingHorizontal: 3,
    paddingVertical: 8,
    borderRadius: 12,
  },
  filterLabel: {
    textAlign: "center",
    fontSize: 12,
    fontWeight: "700",
  },
  pendingDot: {
    position: "absolute",
    top: 5,
    right: 5,
    width: 5,
    height: 5,
    borderRadius: 3,
  },
});
