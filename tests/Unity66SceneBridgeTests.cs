using System;
using UnityEngine;
using UnityEngine.SceneManagement;

// Small Unity API double: only the adapter's public contract is modeled.
namespace UnityEngine.SceneManagement
{
    public struct SceneHandle
    {
        public ulong Value;
        public ulong GetRawData() { return Value; }
    }
    public struct Scene { public SceneHandle handle; }
}
namespace UnityEngine
{
    public class Object
    {
        public static int Destroyed;
        public static void DontDestroyOnLoad(GameObject value) { value.scene = new Scene { handle = new SceneHandle { Value = 0xABCDEF0012345678UL } }; }
        public static void Destroy(GameObject value) { Destroyed++; }
    }
    public class GameObject : Object
    {
        public Scene scene;
        public GameObject(string name) { }
    }
}
public static class Unity66SceneBridgeTests
{
    private static Scene Scene(ulong raw) { return new Scene { handle = new SceneHandle { Value = raw } }; }
    private static void Assert(bool value) { if (!value) throw new Exception("Assertion failed"); }
    public static void Main()
    {
        ulong first = 0x000000010000002AUL, second = 0x000000020000002AUL;
        int a = Unity66SceneBridge.GetHandle(Scene(first)), b = Unity66SceneBridge.GetHandle(Scene(second));
        Assert(a != b); // Same low 32 bits, different entity generations.
        Assert(a == Unity66SceneBridge.GetHandle(Scene(first)));
        Assert(((SceneHandle)Unity66SceneBridge.ToSceneHandle(a)).GetRawData() == first);
        Assert(((SceneHandle)Unity66SceneBridge.ToSceneHandle(b)).GetRawData() == second);
        Assert(Unity66SceneBridge.GetHandle(default(Scene)) == -1);
        Assert(((SceneHandle)Unity66SceneBridge.ToSceneHandle(-1)).GetRawData() == 0);
        Assert(Unity66SceneBridge.GetHandle(Scene(0xABCDEF0012345678UL)) == -12);
        Assert(((SceneHandle)Unity66SceneBridge.ToSceneHandle(-12)).GetRawData() == 0xABCDEF0012345678UL);
        Assert(UnityEngine.Object.Destroyed == 1);
        bool rejected = false;
        try { Unity66SceneBridge.ToSceneHandle(0); } catch (ArgumentOutOfRangeException) { rejected = true; }
        Assert(rejected);
        for (ulong i = 1; i <= 65534; i++) Unity66SceneBridge.GetHandle(Scene(i));
        rejected = false;
        try { Unity66SceneBridge.GetHandle(Scene(65535)); } catch (InvalidOperationException) { rejected = true; }
        Assert(rejected);
        Assert(((SceneHandle)Unity66SceneBridge.ToSceneHandle(a)).GetRawData() == first);
        Console.WriteLine("64-bit uniqueness, round-trip, sentinels, unknown token, capacity: PASS");
    }
}
