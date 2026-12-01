import Constants from "expo-constants";
import { randomUUID } from "expo-crypto";
import { isRunningInExpoGo } from "expo";
import type { DevicePushToken, NotificationResponse } from "expo-notifications";
import * as SecureStore from "expo-secure-store";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { AppState, Linking } from "react-native";
import { api } from "../auth/api";
import type { PhoneNotificationOptions, PhoneNotificationStatus, PhoneNotifications } from "./types";

const channel = "pixel-updates";
const installationKey = "pixel.push.installation";
const projectId = Constants.easConfig?.projectId ?? Constants.expoConfig?.extra?.eas?.projectId;
const configured = Boolean(projectId && Constants.expoConfig?.extra?.androidPushConfigured && !isRunningInExpoGo());
const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

export default function usePhoneNotifications({
  eligible,
  onOpen,
  onReceive,
}: PhoneNotificationOptions): PhoneNotifications {
  const available = configured && eligible;
  const [status, setStatus] = useState<PhoneNotificationStatus>("checking");
  const requestPermission = useRef<(() => void) | null>(null);
  const opened = useEffectEvent(onOpen);
  const received = useEffectEvent(onReceive);

  useEffect(() => {
    if (!available) return;
    const controller = new AbortController();
    const signal = controller.signal;
    const subscriptions: { remove: () => void }[] = [];
    let clearHandler: (() => void) | undefined;
    let queue = Promise.resolve();
    const enqueue = (task: () => Promise<void>) => {
      queue = queue.then(async () => {
        if (!signal.aborted) await task();
      }).catch(() => {
        if (!signal.aborted) setStatus("error");
      });
    };

    const initialize = async () => {
      const notifications = await import("expo-notifications");
      if (signal.aborted) return;
      await notifications.setNotificationChannelAsync(channel, {
        name: "PIXEL updates",
        importance: notifications.AndroidImportance.HIGH,
        sound: "default",
      });
      if (signal.aborted) return;
      let registered: string | null = null;
      let lastResponse: string | undefined;
      const handleResponse = (response: NotificationResponse) => {
        const request = response.notification.request;
        if (signal.aborted || lastResponse === request.identifier) return;
        lastResponse = request.identifier;
        notifications.clearLastNotificationResponse();
        const id = request.content.data?.notification_id;
        if (response.actionIdentifier === notifications.DEFAULT_ACTION_IDENTIFIER && typeof id === "string" && uuid.test(id)) {
          opened(id);
        }
      };
      subscriptions.push(notifications.addNotificationResponseReceivedListener(handleResponse));
      void notifications.getLastNotificationResponseAsync().then((response) => {
        if (response) handleResponse(response);
      }).catch(() => {});

      notifications.setNotificationHandler({
        handleNotification: async () => ({
          shouldShowBanner: !signal.aborted,
          shouldShowList: !signal.aborted,
          shouldPlaySound: !signal.aborted,
          shouldSetBadge: false,
        }),
      });
      clearHandler = () => notifications.setNotificationHandler(null);
      subscriptions.push(notifications.addNotificationReceivedListener(() => received()));

      const sync = async (ask = false, devicePushToken?: DevicePushToken) => {
        let permissions = await notifications.getPermissionsAsync();
        if (!permissions.granted && ask && permissions.canAskAgain) {
          permissions = await notifications.requestPermissionsAsync();
        }
        const settings = await notifications.getNotificationChannelAsync(channel);
        const channelBlocked = settings?.importance === notifications.AndroidImportance.NONE;
        if (signal.aborted) return;
        let installation = await SecureStore.getItemAsync(installationKey);
        if (!permissions.granted || channelBlocked) {
          if (installation && uuid.test(installation) && registered !== "disabled") {
            await api(`/notifications/devices/${installation}/`, { method: "DELETE", signal });
          }
          registered = "disabled";
          if (!signal.aborted) setStatus(permissions.canAskAgain && !channelBlocked ? "permission" : "blocked");
          return;
        }
        if (registered && registered !== "disabled" && !devicePushToken) {
          if (!signal.aborted) setStatus("enabled");
          return;
        }
        if (!installation || !uuid.test(installation)) {
          installation = randomUUID();
          await SecureStore.setItemAsync(installationKey, installation);
        }
        const { data: token } = await notifications.getExpoPushTokenAsync({ projectId, devicePushToken });
        if (signal.aborted) return;
        if (registered !== token) {
          await api(`/notifications/devices/${installation}/`, {
            method: "PUT",
            body: JSON.stringify({ token }),
            signal,
          });
          registered = token;
        }
        if (!signal.aborted) setStatus("enabled");
      };

      requestPermission.current = () => enqueue(() => sync(true));
      subscriptions.push(
        notifications.addPushTokenListener((token) => enqueue(() => sync(false, token))),
        AppState.addEventListener("change", (state) => {
          if (state === "active") {
            received();
            enqueue(() => sync());
          }
        }),
      );
      await sync();
    };
    requestPermission.current = () => enqueue(initialize);
    enqueue(initialize);
    return () => {
      controller.abort();
      requestPermission.current = null;
      subscriptions.forEach((subscription) => subscription.remove());
      clearHandler?.();
    };
  }, [available]);

  return {
    status: available ? status : "unavailable",
    enable: () => {
      if (status === "blocked" || status === "enabled") {
        void Linking.openSettings().catch(() => setStatus("error"));
      } else if (requestPermission.current && status !== "checking") {
        setStatus("checking");
        requestPermission.current();
      }
    },
  };
}
