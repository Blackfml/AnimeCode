package com.kore.mobile;

import android.app.Application;

public class ZenCodeApp extends Application {
    @Override
    public void onCreate() {
        super.onCreate();
        CrashLogger.install(this);
    }
}
