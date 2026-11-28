using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.SceneManagement;

// Adapter tokens are private to Explorer. Never pass them to Unity as entity IDs.
public static class Unity66SceneBridge
{
    private static readonly Dictionary<ulong, int> Tokens = new Dictionary<ulong, int>();
    private static readonly Dictionary<int, SceneHandle> Handles = new Dictionary<int, SceneHandle>();
    private static int nextToken = 1;
    private static bool initialized;
    private static SceneHandle persistent;

    private static void Initialize()
    {
        if (initialized) return;
        var probe = new GameObject("Altiveil.SceneCompatibility.Probe");
        try
        {
            UnityEngine.Object.DontDestroyOnLoad(probe);
            persistent = probe.scene.handle;
            if (persistent.GetRawData() == 0) throw new InvalidOperationException("No persistent scene handle.");
            Tokens.Add(persistent.GetRawData(), -12);
            Handles.Add(-12, persistent);
            initialized = true;
        }
        finally { UnityEngine.Object.Destroy(probe); }
    }

    public static int GetHandle(Scene scene)
    {
        Initialize();
        ulong raw = scene.handle.GetRawData();
        if (raw == 0) return -1; // Explorer's virtual assets scene.
        int token;
        if (Tokens.TryGetValue(raw, out token)) return token;
        if (nextToken > 65536) throw new InvalidOperationException("Scene token capacity reached; restart the game.");
        token = nextToken++;
        Tokens.Add(raw, token);
        Handles.Add(token, scene.handle);
        return token;
    }

    public static object ToSceneHandle(int token)
    {
        Initialize();
        if (token == -1) return default(SceneHandle);
        SceneHandle handle;
        if (!Handles.TryGetValue(token, out handle)) throw new ArgumentOutOfRangeException("token");
        return handle;
    }
}
