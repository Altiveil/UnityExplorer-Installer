using System;
using System.IO;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

// Applies only to the pinned UniverseLib 1.8.0 Mono payload; Python checks its hash first.
public static class Unity66Patch
{
    public static int Main(string[] args)
    {
        try { Run(args); return 0; }
        catch (Exception error) { Console.Error.WriteLine(error.GetType().FullName + ": " + error.Message); return 1; }
    }

    private static void Run(string[] args)
    {
        var resolver = new DefaultAssemblyResolver();
        resolver.AddSearchDirectory(args[3]);
        resolver.AddSearchDirectory(Path.GetDirectoryName(args[0]));
        using (var core = AssemblyDefinition.ReadAssembly(Path.Combine(args[3], "UnityEngine.CoreModule.dll")))
        {
            var entity = core.MainModule.GetType("UnityEngine.EntityId");
            var handle = core.MainModule.GetType("UnityEngine.SceneManagement.SceneHandle");
            if (entity == null || handle == null ||
                !entity.Fields.Any(f => f.Name == "m_rawData" && f.FieldType.MetadataType == MetadataType.UInt64) ||
                !handle.Methods.Any(m => m.Name == "GetRawData" && m.IsPublic && m.Parameters.Count == 0 && m.ReturnType.MetadataType == MetadataType.UInt64))
                throw new InvalidOperationException("Unsupported Unity scene handle layout.");
        }
        using (var target = AssemblyDefinition.ReadAssembly(args[0], new ReaderParameters { AssemblyResolver = resolver }))
        using (var bridge = AssemblyDefinition.ReadAssembly(args[1]))
        {
            var helper = target.MainModule.GetType("UniverseLib.Utility.UnityHelpers");
            var adapter = bridge.MainModule.GetType("Unity66SceneBridge");
            if (helper == null || adapter == null) throw new InvalidOperationException("Unexpected assemblies.");
            var report = new System.Text.StringBuilder();
            foreach (var name in new[] { "GetHandle", "ToSceneHandle" })
            {
                var old = helper.Methods.Single(m => m.Name == name);
                var replacement = adapter.Methods.Single(m => m.Name == name);
                if (old.ReturnType.FullName != replacement.ReturnType.FullName || old.Parameters.Count != 1 ||
                    old.Parameters[0].ParameterType.FullName != replacement.Parameters[0].ParameterType.FullName)
                    throw new InvalidOperationException("Signature mismatch: " + name);
                report.AppendLine(old.FullName);
                foreach (var i in old.Body.Instructions) report.AppendLine("- " + i);
                old.Body = new MethodBody(old);
                var il = old.Body.GetILProcessor();
                il.Emit(OpCodes.Ldarg_0);
                il.Emit(OpCodes.Call, target.MainModule.ImportReference(replacement));
                il.Emit(OpCodes.Ret);
                foreach (var i in old.Body.Instructions) report.AppendLine("+ " + i);
            }
            var ctor = helper.Methods.Single(m => m.Name == ".cctor");
            var fieldName = ctor.Body.Instructions.Single(i => i.OpCode == OpCodes.Ldstr && (string)i.Operand == "m_Data");
            fieldName.Operand = "m_rawData";
            report.AppendLine(".cctor: field lookup m_Data -> m_rawData");
            target.Write(args[2]);
            File.WriteAllText(args[2] + ".diff.txt", report.ToString());
        }
    }
}
