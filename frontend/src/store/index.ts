import { configureStore } from "@reduxjs/toolkit";
import authReducer from "./authSlice";

export function createAppStore() {
  return configureStore({
    reducer: { auth: authReducer },
    // Session/profile state stays in memory; credentials never enter Redux.
    devTools: false,
  });
}
export const store = createAppStore();
export type AppStore = ReturnType<typeof createAppStore>;
export type RootState = ReturnType<AppStore["getState"]>;
export type AppDispatch = AppStore["dispatch"];
