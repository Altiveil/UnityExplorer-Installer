using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

// Compiled as a BepInEx 5 preloader DLL AND a separate one-time preparation tool.
// The preloader edits UnityEngine.CoreModule in memory only.
public static class Unity63SceneCompat
{
    public static IEnumerable<string> TargetDLLs { get { return new[] { "UnityEngine.CoreModule.dll" }; } }

    private static MethodDefinition Conversion(TypeDefinition handle, string input, string output)
    {
        return handle.Methods.Single(m => m.Name == "op_Implicit" && m.Parameters.Count == 1
            && m.Parameters[0].ParameterType.FullName == input && m.ReturnType.FullName == output);
    }

    public static void Patch(AssemblyDefinition assembly)
    {
        var module = assembly.MainModule;
        var scene = module.GetType("UnityEngine.SceneManagement.Scene");
        var handle = module.GetType("UnityEngine.SceneManagement.SceneHandle");
        if (scene == null || handle == null) return;
        if (scene.Methods.Any(m => m.Name == "get_handle" && m.ReturnType.MetadataType == MetadataType.Int32)) return;
        var getter = scene.Methods.Single(m => m.Name == "get_handle" && m.Parameters.Count == 0
            && m.ReturnType.FullName == handle.FullName);
        var convert = Conversion(handle, handle.FullName, "System.Int32");
        var legacy = new MethodDefinition("get_handle", MethodAttributes.Public | MethodAttributes.HideBySig
            | MethodAttributes.SpecialName, module.TypeSystem.Int32);
        var il = legacy.Body.GetILProcessor();
        il.Append(il.Create(OpCodes.Ldarg_0));
        il.Append(il.Create(OpCodes.Call, getter));
        il.Append(il.Create(OpCodes.Call, convert));
        il.Append(il.Create(OpCodes.Ret));
        scene.Methods.Add(legacy);
        Console.WriteLine("[Unity63SceneCompat] Added legacy Scene.get_handle() in memory.");
    }

    private static IEnumerable<TypeDefinition> AllTypes(IEnumerable<TypeDefinition> types)
    {
        foreach (var type in types)
        {
            yield return type;
            foreach (var child in AllTypes(type.NestedTypes)) yield return child;
        }
    }

    // Inputs are staged plugin files, never original game DLLs.
    public static void ExpandBranches(MethodDefinition method)
    {
        foreach (var instruction in method.Body.Instructions)
        {
            // Keep long forms: inserting bytes must never wrap a signed 8-bit offset.
            switch (instruction.OpCode.Code)
            {
                case Code.Br_S: instruction.OpCode = OpCodes.Br; break;
                case Code.Brfalse_S: instruction.OpCode = OpCodes.Brfalse; break;
                case Code.Brtrue_S: instruction.OpCode = OpCodes.Brtrue; break;
                case Code.Beq_S: instruction.OpCode = OpCodes.Beq; break;
                case Code.Bge_S: instruction.OpCode = OpCodes.Bge; break;
                case Code.Bge_Un_S: instruction.OpCode = OpCodes.Bge_Un; break;
                case Code.Bgt_S: instruction.OpCode = OpCodes.Bgt; break;
                case Code.Bgt_Un_S: instruction.OpCode = OpCodes.Bgt_Un; break;
                case Code.Ble_S: instruction.OpCode = OpCodes.Ble; break;
                case Code.Ble_Un_S: instruction.OpCode = OpCodes.Ble_Un; break;
                case Code.Blt_S: instruction.OpCode = OpCodes.Blt; break;
                case Code.Blt_Un_S: instruction.OpCode = OpCodes.Blt_Un; break;
                case Code.Bne_Un_S: instruction.OpCode = OpCodes.Bne_Un; break;
                case Code.Leave_S: instruction.OpCode = OpCodes.Leave; break;
            }
        }
    }

    public static int Main(string[] args)
    {
        try
        {
            if (args.Length != 3) throw new ArgumentException("core-module plugin-dll report-json");
            using (var core = AssemblyDefinition.ReadAssembly(args[0]))
            using (var plugin = AssemblyDefinition.ReadAssembly(args[1], new ReaderParameters { ReadWrite = true }))
            {
                var scene = core.MainModule.GetType("UnityEngine.SceneManagement.Scene");
                var handle = core.MainModule.GetType("UnityEngine.SceneManagement.SceneHandle");
                if (scene == null || handle == null) throw new NotSupportedException("SceneHandle unavailable");
                var field = scene.Fields.Single(f => f.Name == "m_Handle" && f.FieldType.FullName == handle.FullName);
                var convert = Conversion(handle, "System.Int32", handle.FullName);
                Conversion(handle, handle.FullName, "System.Int32");
                var matches = new List<Tuple<MethodDefinition, Instruction>>();
                int getters = 0;
                foreach (var type in AllTypes(plugin.MainModule.Types))
                foreach (var method in type.Methods.Where(m => m.HasBody))
                foreach (var instruction in method.Body.Instructions)
                {
                    var mr = instruction.Operand as MethodReference;
                    if (mr != null && mr.FullName == "System.Int32 UnityEngine.SceneManagement.Scene::get_handle()") getters++;
                    var fr = instruction.Operand as FieldReference;
                    if (fr == null || fr.FullName != "System.Int32 UnityEngine.SceneManagement.Scene::m_Handle") continue;
                    if (instruction.OpCode != OpCodes.Stfld) throw new NotSupportedException("Unexpected field operation: " + instruction);
                    matches.Add(Tuple.Create(method, instruction));
                }
                var changes = new List<string>();
                foreach (var method in matches.Select(p => p.Item1).Distinct())
                {
                    foreach (var branch in method.Body.Instructions.Where(i => i.OpCode.OperandType == OperandType.ShortInlineBrTarget))
                        changes.Add(method.FullName + " @ IL_" + branch.Offset.ToString("X4") + ": expand " + branch.OpCode.Name + " to long branch");
                    ExpandBranches(method);
                }
                foreach (var pair in matches)
                {
                    var method = pair.Item1;
                    var instruction = pair.Item2;
                    changes.Add(method.FullName + " @ IL_" + instruction.Offset.ToString("X4")
                        + ": - stfld int32 Scene.m_Handle; + call SceneHandle.op_Implicit(int32); stfld SceneHandle Scene.m_Handle");
                    instruction.OpCode = OpCodes.Call;
                    instruction.Operand = plugin.MainModule.ImportReference(convert);
                    method.Body.GetILProcessor().InsertAfter(instruction,
                        Instruction.Create(OpCodes.Stfld, plugin.MainModule.ImportReference(field)));
                }
                if (matches.Count > 0) plugin.Write();
                File.WriteAllText(args[2], "{\"getterReferences\":" + getters + ",\"fieldWrites\":" + matches.Count + "}");
                File.WriteAllLines(args[2] + ".diff.txt", changes.ToArray());
            }
            using (var verified = AssemblyDefinition.ReadAssembly(args[1]))
            {
                foreach (var type in AllTypes(verified.MainModule.Types))
                foreach (var method in type.Methods.Where(m => m.HasBody))
                {
                    var valid = new HashSet<Instruction>(method.Body.Instructions);
                    foreach (var ins in method.Body.Instructions)
                    {
                        var fr = ins.Operand as FieldReference;
                        if (fr != null && fr.FullName == "System.Int32 UnityEngine.SceneManagement.Scene::m_Handle")
                            throw new InvalidOperationException("Unpatched int32 Scene.m_Handle remains in " + method.FullName);
                        if (ins.OpCode.FlowControl == FlowControl.Branch || ins.OpCode.FlowControl == FlowControl.Cond_Branch)
                        {
                            if (ins.OpCode.Code == Code.Switch)
                            {
                                var targets = ins.Operand as Instruction[];
                                if (targets == null || targets.Any(t => t == null || !valid.Contains(t)))
                                    throw new InvalidOperationException("Broken switch target in " + method.FullName);
                            }
                            else
                            {
                                var target = ins.Operand as Instruction;
                                if (target == null || !valid.Contains(target))
                                    throw new InvalidOperationException("Broken branch target in " + method.FullName);
                            }
                        }
                    }
                    foreach (var eh in method.Body.ExceptionHandlers)
                    {
                        if ((eh.TryStart != null && !valid.Contains(eh.TryStart)) ||
                            (eh.TryEnd != null && !valid.Contains(eh.TryEnd)) ||
                            (eh.HandlerStart != null && !valid.Contains(eh.HandlerStart)) ||
                            (eh.HandlerEnd != null && !valid.Contains(eh.HandlerEnd)) ||
                            (eh.FilterStart != null && !valid.Contains(eh.FilterStart)))
                            throw new InvalidOperationException("Broken exception handler in " + method.FullName);
                    }
                }
            }
            return 0;
        }
        catch (Exception e) { Console.Error.WriteLine(e); return 1; }
    }
}
