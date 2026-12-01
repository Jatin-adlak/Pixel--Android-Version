export type PhoneNotificationStatus = "unavailable" | "checking" | "permission" | "blocked" | "enabled" | "error";

export type PhoneNotifications = {
  status: PhoneNotificationStatus;
  enable: () => void;
};

export type PhoneNotificationOptions = {
  eligible: boolean;
  onOpen: (id: string) => void;
  onReceive: () => void;
};
