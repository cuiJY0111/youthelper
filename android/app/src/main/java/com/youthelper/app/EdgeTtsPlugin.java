package com.youthelper.app;

import android.os.Handler;
import android.os.Looper;
import android.util.Base64;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Iterator;
import java.util.concurrent.TimeUnit;

import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.WebSocket;
import okhttp3.WebSocketListener;
import okio.ByteString;

/**
 * 微软 Edge 在线语音合成的原生通道。
 *
 * 安卓的浏览器 WebSocket 不允许自定义请求头，微软那边会拒掉，
 * 所以这里用 OkHttp 走原生 WebSocket；协议内容仍由前端的 TS 核心生成。
 *
 * 规矩只有一条：不管成功、失败还是超时，都必须回一句话给前端。
 * 插件方法一旦抛异常，Capacitor 只会打日志、不会回调，
 * 前端那个 await 就永远不返回，界面会一直停在「正在合成语音」。
 */
@CapacitorPlugin(name = "EdgeTts")
public class EdgeTtsPlugin extends Plugin {

    /** 复用一个客户端，省掉每次合成的握手开销。 */
    private static final OkHttpClient CLIENT = new OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(0, TimeUnit.MILLISECONDS)
            .pingInterval(15, TimeUnit.SECONDS)
            .build();

    /** 一次合成的状态：只允许回一次话。 */
    private static final class Session {
        final PluginCall call;
        final ByteArrayOutputStream audio = new ByteArrayOutputStream();
        final Handler timer = new Handler(Looper.getMainLooper());
        final WebSocket[] socket = new WebSocket[1];
        volatile boolean settled = false;
        Runnable timeoutTask;

        Session(PluginCall call) {
            this.call = call;
        }

        void succeed() {
            if (settled) {
                return;
            }
            settled = true;
            if (timeoutTask != null) {
                timer.removeCallbacks(timeoutTask);
            }
            closeSocket(1000, "done");
            JSObject result = new JSObject();
            result.put("audio", Base64.encodeToString(audio.toByteArray(), Base64.NO_WRAP));
            call.resolve(result);
        }

        void fail(String message) {
            if (settled) {
                return;
            }
            settled = true;
            if (timeoutTask != null) {
                timer.removeCallbacks(timeoutTask);
            }
            closeSocket(1000, "fail");
            call.reject(message);
        }

        private void closeSocket(int code, String reason) {
            try {
                if (socket[0] != null) {
                    socket[0].close(code, reason);
                }
            } catch (Throwable ignored) {
                // 忽略
            }
        }
    }

    @PluginMethod
    public void synthesize(final PluginCall call) {
        final String url = call.getString("url");
        final String config = call.getString("config");
        final String ssml = call.getString("ssml");
        Integer timeoutValue = call.getInt("timeoutMs", 30000);
        final long timeoutMs = timeoutValue == null ? 30000L : timeoutValue.longValue();

        if (url == null || config == null || ssml == null) {
            call.reject("参数不完整");
            return;
        }

        final Session session = new Session(call);

        try {
            Request.Builder builder = new Request.Builder().url(url);
            JSObject headers = call.getObject("headers");
            if (headers != null) {
                Iterator<String> keys = headers.keys();
                while (keys.hasNext()) {
                    String key = keys.next();
                    String value = headers.getString(key);
                    if (value != null) {
                        builder.addHeader(key, value);
                    }
                }
            }

            session.timeoutTask = new Runnable() {
                @Override
                public void run() {
                    session.fail("合成语音等太久了，服务一直没回应");
                }
            };
            session.timer.postDelayed(session.timeoutTask, timeoutMs);

            WebSocket socket = CLIENT.newWebSocket(builder.build(), new WebSocketListener() {
                @Override
                public void onOpen(WebSocket ws, Response response) {
                    ws.send(config);
                    ws.send(ssml);
                }

                @Override
                public void onMessage(WebSocket ws, String text) {
                    if (text == null) {
                        return;
                    }
                    if (text.contains("turn.end")) {
                        // 服务说完了：音频齐了就直接交账，不用等关闭握手
                        if (session.audio.size() > 0) {
                            session.succeed();
                        } else {
                            try {
                                ws.close(1000, "done");
                            } catch (Throwable ignored) {
                                // 忽略
                            }
                        }
                        return;
                    }
                    if (text.toLowerCase().contains("error")) {
                        session.fail("语音服务拒绝了这个请求：" + text.replaceAll("\\s+", " ").trim());
                    }
                }

                @Override
                public void onMessage(WebSocket ws, ByteString bytes) {
                    byte[] data = bytes.toByteArray();
                    if (data.length < 4) {
                        return;
                    }
                    int headerLen = ((data[0] & 0xff) << 8) | (data[1] & 0xff);
                    if (headerLen + 2 > data.length) {
                        return;
                    }
                    String header = new String(data, 2, headerLen, StandardCharsets.UTF_8);
                    if (header.toLowerCase().contains("path:audio")) {
                        session.audio.write(data, headerLen + 2, data.length - headerLen - 2);
                    }
                }

                @Override
                public void onFailure(WebSocket ws, Throwable t, Response response) {
                    String why = t == null ? "未知错误" : String.valueOf(t.getMessage());
                    session.fail("连不上语音合成服务：" + why);
                }

                @Override
                public void onClosing(WebSocket ws, int code, String reason) {
                    ws.close(1000, null);
                }

                @Override
                public void onClosed(WebSocket ws, int code, String reason) {
                    if (session.audio.size() > 0) {
                        session.succeed();
                    } else {
                        session.fail("语音服务没有返回音频（可能是网络被拦或服务拒绝了这个请求）");
                    }
                }
            });
            session.socket[0] = socket;
        } catch (Throwable e) {
            // 这里必须自己回话：插件方法抛异常的话 Capacitor 不会回调前端，
            // 界面就会一直停在「正在合成语音」。
            session.fail("语音合成没启动成功：" + (e == null ? "未知错误" : String.valueOf(e.getMessage())));
        }
    }
}
