package com.voiceassistant.app;

import android.os.Bundle;
import android.webkit.WebView;

import androidx.activity.OnBackPressedCallback;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        registerPlugin(UsageStatsPlugin.class);
        // 安卓返回键/全面屏手势：先让前端逐级返回，只有根页面才退出 app
        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                WebView webView = getBridge() != null ? getBridge().getWebView() : null;
                if (webView == null) {
                    finish();
                    return;
                }
                webView.evaluateJavascript(
                    "!!(window.__handleAndroidBack && window.__handleAndroidBack())",
                    handled -> {
                        if (!"true".equals(handled)) {
                            finish();
                        }
                    }
                );
            }
        });
    }
}
