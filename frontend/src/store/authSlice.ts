import { createSlice, type PayloadAction } from "@reduxjs/toolkit";
import type { User } from "../types";

export interface AuthState {
  user: User | null;
  loading: boolean;
  connectionError: string;
}
const initialState: AuthState = {
  user: null,
  loading: true,
  connectionError: "",
};
const authSlice = createSlice({
  name: "auth",
  initialState,
  reducers: {
    sessionReceived(state, action: PayloadAction<User>) {
      state.user = action.payload;
      state.connectionError = "";
    },
    sessionChecked(state) {
      state.loading = false;
    },
    connectionFailed(state, action: PayloadAction<string>) {
      state.connectionError = action.payload;
    },
    passwordChangeRequired(state) {
      if (state.user) state.user.must_change_password = true;
    },
    sessionCleared() {
      return { ...initialState, loading: false };
    },
  },
});
export const {
  sessionReceived,
  sessionChecked,
  connectionFailed,
  passwordChangeRequired,
  sessionCleared,
} = authSlice.actions;
export default authSlice.reducer;
