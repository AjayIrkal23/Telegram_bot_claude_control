/** The part of Telegram's `window.Telegram.WebApp` that the app uses (Bot API 6.0 to 9.6). */
export type BottomButton = {
  setParams(params: {
    text?: string; color?: string | false; text_color?: string | false; is_visible?: boolean; is_active?: boolean; position?: 'left' | 'right' | 'top' | 'bottom';
  }): void;
  onClick(handler: () => void): void;
  showProgress(leaveActive?: boolean): void;
  hideProgress(): void;
};

export type BiometricManager = {
  isInited: boolean; isBiometricAvailable: boolean; isAccessRequested: boolean; isAccessGranted: boolean; isBiometricTokenSaved: boolean;
  biometricType: 'finger' | 'face' | 'unknown';
  init(callback?: () => void): void;
  requestAccess(params: { reason?: string }, callback: (granted: boolean) => void): void;
  authenticate(params: { reason?: string }, callback: (ok: boolean, token?: string | null) => void): void;
  updateBiometricToken(token: string, callback: (applied: boolean) => void): void;
  openSettings(): void;
};

export type TelegramWebApp = {
  initData: string;
  initDataUnsafe: { user?: { first_name?: string } };
  platform: string;
  colorScheme: 'light' | 'dark';
  isVersionAtLeast(version: string): boolean;
  isFullscreen?: boolean;
  viewportStableHeight?: number;
  ready(): void;
  expand(): void;
  close(): void;
  onEvent(name: string, handler: (event?: any) => void): void;
  offEvent(name: string, handler: (event?: any) => void): void;
  setHeaderColor(color: string): void;
  setBackgroundColor(color: string): void;
  setBottomBarColor(color: string): void;
  enableClosingConfirmation(): void;
  disableClosingConfirmation(): void;
  enableVerticalSwipes(): void;
  disableVerticalSwipes(): void;
  requestFullscreen(): void;
  exitFullscreen(): void;
  openLink(url: string): void;
  openTelegramLink(url: string): void;
  downloadFile(params: { url: string; file_name: string }, callback?: (accepted: boolean) => void): void;
  showPopup(params: { title?: string; message: string; buttons?: { id?: string; type?: string; text?: string }[] }, callback?: (id: string) => void): void;
  showScanQrPopup(params: { text?: string }, callback?: (text: string) => boolean | void): void;
  closeScanQrPopup(): void;
  MainButton: BottomButton;
  SecondaryButton: BottomButton;
  BackButton: { show(): void; hide(): void; onClick(handler: () => void): void };
  HapticFeedback: {
    impactOccurred(style: 'light' | 'medium' | 'heavy'): void;
    notificationOccurred(type: 'success' | 'warning' | 'error'): void;
    selectionChanged(): void;
  };
  BiometricManager: BiometricManager;
};

declare global {
  interface Window { Telegram?: { WebApp?: TelegramWebApp } }
}
