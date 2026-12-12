#!/usr/bin/env python
# -*- coding: UTF-8 -*-

import xml.etree.ElementTree as ET
import codecs
import os
import sys

                    
class osoba:
    
    def datumString(self):
        datum=""
        nar=False
        
        if self.nar!=None and self.nar.strip()!="":
            datum=self.nar.strip()
            nar=True
        if self.um!=None and self.um.strip()!="":
            if nar==True:
                datum=datum+"-"
            else:
                datum=datum+"+"
            datum=datum+self.um.strip()
            
        if datum=="":
            return ""
        else:
            return "("+datum+")"
            
    def datumDruh(self):
        datum=""
        nar=False
        
        if self.narD!=None and self.narD.strip()!="":
            datum=self.narD.strip()
            nar=True
        if self.umD!=None and self.umD.strip()!="":
            if nar==True:
                datum=datum+"-"
            else:
                datum=datum+"+"
            datum=datum+self.umD.strip()
            
        if datum=="":
            return ""
        else:
            return "("+datum+")" 
   
    def jmenoAdresa(self):
        jmeno=""
        if self.ht!=None and self.ht.strip()!="":
            jmeno='<a href="./stranky/'+self.ht+'">'+self.jm+" "+self.pr+"</a>"
        else:
            jmeno=self.jm+" "+self.pr
        return jmeno
    
    def jmenoAdresaDruh(self):
        jmeno=""
        if self.htD!=None and self.htD.strip()!="":
            jmeno='<a href="./stranky/'+self.htD+'">'+self.jmD+" "+self.prD+"</a>"
        else:
            jmeno=self.jmD+" "+self.prD
        return jmeno    
            
    def vypis(self):
        if(self.druhBool):
            return ("<td colspan="+str(max(self.sirka,1))+' align="center"> <span class="potomek" title="ID:'+self.ID+'">'+
            self.jmenoAdresa()+" "+self.datumString()+"</span>+"+
                '<span class=druh title=ID:'+self.ID_druh+">"+self.jmenoAdresaDruh()+" "+self.datumDruh()+"</span>"
                "</td>" )
                
        else:
            return ("<td colspan="+str(max(self.sirka,1))+' align="center"> <span class="potomek" title="ID:'+self.ID+'">'+'  <font color=red><i>'+
            self.jmenoAdresa()+" "+self.datumString()+"</i></font></span></td>" )
        
    def info(self):
        if(self.druhBool):
            print(self.jm,self.pr,"(+",self.jmD,self.prD,")",  self.sirka)
        else:
            print(self.jm,self.pr, self.sirka, self.ht)
            
    def __init__(self,osoba,predek,root_DATA,druh=None):
        self.druhBool=False
        
        self.ID=osoba.get("id")
        if self.ID!=None and (self.ID=="html" or self.ID==""): # spatne vyplnene ID
            print ("ID Error: ",self.ID, self.pr, self.jm)
        
      
        osoba_ID_list= [iter for iter in root_DATA.findall("pot")+root_DATA.findall("druh") if iter.get("id")==self.ID] # vyhodi jeden nebo pro root zadny vysledek
        if predek==None:#koren, tedy nazev rodok, zadne info nebude nacteno, osoba je XML zaznam z rodok.xml
            osoba_ID=osoba
        else: 
            try:
                osoba_ID=osoba_ID_list[0]
            except:
                sys.exit("Osoba "+osoba.get("jm")+" "+osoba.get("pr")+"s ID "+str(self.ID)+ " patrne chybi ve souboru DATA")
              
        
        
        # dalsi info z ID.xml souboru
        self.jm=osoba_ID.get("jm")
        self.pr=osoba_ID.get("pr")
        
        self.sirka=0
        
        self.ht=osoba_ID.get("ht")
        self.nar=osoba_ID.get("nar")
        self.um=osoba_ID.get("um")
        
        self.pred=predek
        self.potomci=[]
        
        #INFO o Druhovi
        if(druh is not None):
            self.druhBool=True
            
            self.ID_druh=druh.get("id")
            if ( self.ID_druh=="html" or self.ID_druh==""): #chybi ID, nebo zamena za html
                print("ID Error: ",self.ID, self.pr, self.jm)
    
            druh_DATA=[iter for iter in root_DATA.findall("pot")+root_DATA.findall("druh") if iter.get("id")==self.ID_druh][0] # vyhodi jen jeden vysledek v budoucnu by to chtělo víc pro více partnerů jednoho člověka

            
            self.jmD=druh_DATA.get("jm")
            self.prD=druh_DATA.get("pr")
            self.htD=druh_DATA.get("ht")
            self.narD=druh_DATA.get("nar")
            self.umD=druh_DATA.get("um")

        
        
def projdiDetiXML(predekXML,predek,root_DATA,uroven):
    global maxUroven
    
    if uroven>maxUroven:
        maxUroven=uroven
        
    for clovekXML in predekXML.findall("pot"):
        clovek=osoba(clovekXML,predek,root_DATA,clovekXML.find("druh"))
        
        sirka=len(clovekXML.findall("pot"))
        clovek.sirka=sirka
        if(sirka>1):
            projdiZpet_nastavSirku(predek,sirka-1)
        
        predek.potomci.append(clovek)
        
        projdiDetiXML(clovekXML,clovek,root_DATA,uroven+1)
        
            
    
    
# zveda sirku predku o (pocet deti-1) jakéhokoliv potomka
def projdiZpet_nastavSirku(predek,pridej):
    predek.sirka=predek.sirka+ pridej
    if(predek.pred is not None):
        projdiZpet_nastavSirku(predek.pred,pridej)
        #predek.info()
            

def projdiDeti(clovek,radky,root_DATA,uroven):
    global maxUroven
    global pocet
    global pocetCelkem
    global ids
    
    radky[uroven]=radky[uroven]+" "+clovek.vypis()
    
    pocet+=1 # in current tree
                
    if clovek.ID not in ids:
            ids.append(clovek.ID)
            pocetCelkem+=1
    #else:
        #print clovek.jm," ", clovek.pr," ", clovek.ID
            
    if clovek.druhBool:
        pocet+=1
        if clovek.ID_druh not in ids:
            ids.append(clovek.ID_druh)
            pocetCelkem+=1

        #else:
            #print clovek.jmD," ", clovek.prD," ", clovek.ID_druh
        
    
    
    if clovek.potomci==[]: # no children-empty cells, no border
        for i in range(uroven+1,maxUroven):
            radky[i]=radky[i]+"<td style='border-right:none;border-left:none;border-bottom:none;border-top:none'> </td>"
            
    for dite in clovek.potomci:
        projdiDeti(dite,radky,root_DATA,uroven+1)
  
        
def zapis(radky,rodok):
    global maxUroven
    
    
    for i in range(maxUroven):
        radky[i]="<tr>"+radky[i]+"</tr>"
        
    save=codecs.open(rodok+".htm", "w", "utf-8")
    save.write('<meta http-equiv="Content-Type" content="text/html; charset=UTF-8"/>'+"\n")
    save.write('<link rel="stylesheet" type="text/css" href="styl.css">'+"\n")
    save.write('<table style="width:100%" border="1">\n')
    for line in radky:
        save.write(line+"\n")
    save.write('</table>')
    save.close()


      
def main():
    global maxUroven
    global pocet
    global pocetCelkem
    
    #rodok=raw_input("Zadej rodokmen:")
    tree_ID = ET.parse("DATA.xml")
    root_DATA = tree_ID.getroot()
            
    for file in os.listdir("./"): # seeking for the XML files
        if(file[-4:]=='.xml' and file!="DATA.xml"):
            print("V rodokmenu "+file),
            #tree = ET.parse(rodok+".xml")
            
            tree = ET.parse(file)
            root = tree.getroot()
            
            koren=osoba(root,None,root_DATA)
            projdiDetiXML(root,koren,root_DATA,0)
            
            
            radky = [""] * maxUroven
            
            for dite in koren.potomci:
                projdiDeti(dite,radky,root_DATA,0)
            
            zapis(radky,file.split(".")[0])
            print(" se nachází "+str(pocet)+" lidí.")
            pocet=0
    print ("\n")
    print("Celkem se v rodokmenech nachazi " + str(pocetCelkem)+" různých lidí.")

if __name__ == '__main__':
    maxUroven=0
    pocet=0
    pocetCelkem=0
    ids=[""]
    main()
