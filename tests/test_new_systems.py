import os
from agents.skill_agent.skill_manager import skill_manager
from services.memory.token_juice import token_juice

def test_skill_system():
    print("Testing Skill System...")
    desc = "Test task for skill extraction"
    steps = ["Step 1: Setup", "Step 2: Execute", "Step 3: Verify"]
    skill_id = skill_manager.extract_skill(desc, steps, "print('hello')", "Success")
    print(f"Skill extracted with ID: {skill_id}")
    
    relevant = skill_manager.find_relevant_skills("test task")
    print(f"Found {len(relevant)} relevant skills")
    for s in relevant:
        print(f"- {s['skill_id']} (Score: {s['relevance_score']})")

def test_token_juice():
    print("\nTesting TokenJuice...")
    long_text = "This is a long text. " * 500
    token_count = token_juice.count_tokens(long_text)
    print(f"Original token count: {token_count}")
    
    # We can't really test the LLM squeeze without a real key, but we can test the code output squeeze
    output = "Line 1\nLine 2\n" + "Middle Line\n" * 100 + "Error: Something went wrong\n" + "End Line"
    squeezed = token_juice.squeeze_code_output(output, max_lines=20)
    print("Squeezed code output:")
    print(squeezed)

if __name__ == "__main__":
    try:
        test_skill_system()
        test_token_juice()
        print("\nBasic tests passed!")
    except Exception as e:
        print(f"\nTest failed: {e}")
