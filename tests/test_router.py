import asyncio
from graph.pipeline import build_pipeline
from graph.state import GraphState

async def test():
    print("Testing Pipeline with Empty String and a File...")
    graph = build_pipeline()
    import os
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    state = {
        "user_input": "",
        "files": [os.path.join(project_root, "Bankloan_Cleanedv1.csv")],
        "chat_history": []
    }
    
    # Run the graph
    app = graph.compile()
    final_state = await app.ainvoke(state)
    
    print("\n[RESULT]")
    print(f"Selected Block: {final_state.get('selected_block')}")
    print(f"Current Step: {final_state.get('current_step')}")
    print(f"Error (if any): {final_state.get('error')}")

if __name__ == "__main__":
    asyncio.run(test())
